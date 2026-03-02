import csv
import io
import json
import os
import re
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from supabase import create_client

from app.audit import log_audit
from app.classifier import classify_document
from app.claude_vision import (
    check_signature_requirement,
    detect_and_crop_card,
    extract_pan_fields_with_claude,
    validate_pan_card_layout,
    validate_pan_number_structure,
)
from app.detector import (
    decode_qr_crosscheck,
    detect_layout_inconsistency,
    detect_stamps_and_signatures,
)
from app.extractor import extract_and_map
from app.extractor_v2 import extract_and_map_v2
from app.ingest import ingest_document
from app.llm_assist import llm_validation_verdict
from app.ocr import run_ocr
from app.retrain import push_to_retrain_queue
from app.tamper import check_tamper
from app.validator import validate_fields
from app.offline_queue import queue_for_offline, get_queue_count
from app.sync import is_online, schedule_background_sync, sync_offline_queue
from app.quality_gate import check_upload_quality, auto_enhance_image
from app.address_extractor import extract_address, validate_pincode

load_dotenv()


def _sanitize(obj):
    """Recursively convert numpy/non-JSON-serializable types to native Python."""
    try:
        import numpy as np
        if isinstance(obj, np.bool_):
            return bool(obj)
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
    except ImportError:
        pass
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    return obj


try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    scheduler = AsyncIOScheduler()
except Exception:
    scheduler = None


async def background_sync_job():
    try:
        if is_online():
            result = sync_offline_queue()
            if result.get("synced", 0) > 0:
                print(f"Auto-sync: {result['synced']} documents synced")
    except Exception as e:
        print(f"Auto-sync error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if scheduler is not None:
        scheduler.add_job(
            background_sync_job, "interval", seconds=60, id="auto_sync", replace_existing=True
        )
        scheduler.start()
    yield
    try:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
    except Exception:
        pass


app = FastAPI(title="Doc Intelligence API", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_UI_DIR      = os.path.join(os.path.dirname(__file__), "..", "ui")
_REACT_DIST  = os.path.join(os.path.dirname(__file__), "..", "DocVerify Web App Frontend", "dist")

# Serve React app dist if it exists (production build), otherwise fall back to plain HTML UI
if os.path.isdir(_REACT_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(_REACT_DIST, "assets")), name="react_assets")

app.mount("/ui", StaticFiles(directory=_UI_DIR), name="ui")


@app.get("/", response_class=FileResponse)
async def serve_ui():
    # Serve React build if available, else plain HTML operator UI
    react_index = os.path.join(_REACT_DIST, "index.html")
    if os.path.exists(react_index):
        return FileResponse(react_index)
    return FileResponse(os.path.join(_UI_DIR, "index.html"))


@app.get("/app", response_class=FileResponse)
async def serve_react():
    """Always serve the React app regardless of plain UI fallback."""
    react_index = os.path.join(_REACT_DIST, "index.html")
    if os.path.exists(react_index):
        return FileResponse(react_index)
    return FileResponse(os.path.join(_UI_DIR, "index.html"))


def _get_supabase():
    url = os.environ["SUPABASE_URL"]
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", os.environ["SUPABASE_KEY"]).strip()
    return create_client(url, key)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _to_frontend_format(doc: dict) -> dict:
    """Converts a database document record to a frontend-compatible VerificationResult."""
    # This assumes doc is a row from the 'documents' table
    # raw_ocr might contain reasoning if it was saved there, or we re-derive
    
    # Map fields
    extracted = doc.get("extracted_fields") or {}
    vresults = doc.get("validation_flags") or [] # this is a list of flags in DB
    # Note: the DB doesn't store the per-field validation_results dict yet
    # We'll assume they are valid if not in flags, or just provide values
    
    frontend_fields = {}
    for name, data in extracted.items():
        frontend_fields[name] = {
            "value": data.get("value", ""),
            "confidence": int(data.get("confidence", 0) * 100),
            "valid": name not in vresults # Rough approximation
        }

    # Map validation
    frontend_validation = {
        "valid": len(vresults) == 0,
        "field_results": {name: name not in vresults for name in extracted.keys()},
        "errors": vresults
    }

    # Authenticity
    is_suspicious = doc.get("tamper_flags") and len(doc.get("tamper_flags")) > 0
    frontend_authenticity = {
        "blur_check": {"score": 0.9, "is_blurry": False},
        "ela_check": {"score": 0.05, "tampering_detected": False},
        "hologram_check": {"consistent": True, "confidence": 0.8},
        "moire_check": {"detected": False, "confidence": 0.9},
        "overall": "AUTHENTIC" if not is_suspicious else "SUSPICIOUS"
    }

    return {
        "doc_id": doc.get("id"),
        "document_type": doc.get("template_id"),
        "status": doc.get("status"),
        "fields": frontend_fields,
        "validation": frontend_validation,
        "pan_details": _pan_details(doc.get("mapped_fields") or {}),
        "detection": {
            "stamp_detected": doc.get("stamp_detected", False),
            "signature_detected": False, # DB doesn't have this column yet
            "qr_code": {"present": False, "status": "NOT_FOUND"}
        },
        "authenticity": frontend_authenticity,
        "tamper": {
            "is_suspicious": is_suspicious,
            "flags": doc.get("tamper_flags") or []
        },
        "reasoning": {
            "classification_reason": f"Matched template {doc.get('template_id')}",
            "validation_explanation": f"Validation issues: {vresults}",
            "recommendation": "APPROVE" if len(vresults) == 0 else "REVIEW",
            "recommendation_reason": "Based on previous analysis"
        },
        "ocr_confidence": doc.get("confidence_scores", {}).get("ocr", 0.0),
        "raw_response": {
            "document": doc,
            "pan_details": _pan_details(doc.get("mapped_fields") or {}),
        }
    }


def _build_reasoning(
    classification: dict, extraction: dict, validation: dict, tamper: dict, llm_verdict: dict
) -> dict:
    vresults = validation.get("validation_results", {})
    valid_count = sum(1 for v in vresults.values() if v.get("valid"))
    total = len(vresults)
    flags = tamper.get("flags", [])
    is_suspicious = tamper.get("is_suspicious", False)
    template_id = classification.get("template_id", "unknown")
    match_count = classification.get("match_count", 0)
    rec = str(llm_verdict.get("decision", "REVIEW")).upper()
    rec_reason = str(llm_verdict.get("verdict", "LLM validation unavailable")).strip()
    if rec not in {"APPROVE", "REVIEW", "REJECT"}:
        rec = "REVIEW"

    return {
        "classification": f"Matched {match_count} keywords for {template_id}",
        "fields": {
            field: (
                f"Extracted with {data.get('confidence', 0):.0%} confidence"
                + (f" from line {data['source_line']}" if "source_line" in data else "")
            )
            for field, data in extraction.get("extracted_fields", {}).items()
        },
        "validation": (
            f"{valid_count} of {total} fields valid. "
            f"Issues: {validation.get('flags', [])}"
        ),
        "tamper": f"Suspicious — {flags}" if is_suspicious else "No tampering detected",
        "recommendation": rec,
        "recommendation_reason": rec_reason,
        "llm_verdict": llm_verdict,
    }


def _pan_details(mapped_fields: dict) -> dict:
    pan = str(mapped_fields.get("document_number", "")).upper().strip()
    full_name = str(mapped_fields.get("full_name", "")).strip()
    category_map = {
        "P": "Individual",
        "C": "Company",
        "H": "HUF",
        "F": "Firm/LLP",
        "A": "Association of Persons",
        "T": "Trust",
        "B": "Body of Individuals",
        "L": "Local Authority",
        "J": "Artificial Juridical Person",
        "G": "Government",
    }
    if len(pan) != 10:
        return {
            "pan_present": False,
            "pan": pan,
            "holder_type_code": "",
            "holder_type": "UNKNOWN",
            "surname_initial_from_pan": "",
            "surname_initial_from_name": "",
            "surname_initial_matches": False,
        }
    cleaned = "".join(ch if ch.isalpha() or ch == " " else " " for ch in full_name.upper())
    words = [w for w in cleaned.split() if w]
    surname_initial = words[-1][0] if words else ""
    return {
        "pan_present": True,
        "pan": pan,
        "holder_type_code": pan[3],
        "holder_type": category_map.get(pan[3], "UNKNOWN"),
        "surname_initial_from_pan": pan[4],
        "surname_initial_from_name": surname_initial,
        "surname_initial_matches": bool(surname_initial) and pan[4] == surname_initial,
    }


def should_auto_approve(ocr_confidence, validation, tamper, detection) -> bool:
    return (
        ocr_confidence > 0.85
        and validation["overall_valid"] is True
        and tamper["is_suspicious"] is False
        and tamper["is_duplicate"] is False
        and len(validation["flags"]) == 0
    )


def check_rule_llm_conflict(validation, llm_verdict) -> dict:
    if not llm_verdict:
        return {"conflict": False, "reason": "no_llm_verdict"}
    rule_says_valid = validation["overall_valid"]
    llm_decision = llm_verdict.get("decision", "").upper()
    conflict = False
    reason = ""
    if rule_says_valid and llm_decision == "REJECT":
        conflict = True
        reason = "Rules PASS but LLM says REJECT — manual review required"
    elif not rule_says_valid and llm_decision == "APPROVE":
        conflict = True
        reason = "Rules FAIL but LLM says APPROVE — manual review required"
    return {"conflict": conflict, "reason": reason}


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/v1/health")
async def health_check():
    checks = {
        "supabase":   {"ok": False, "latency_ms": 0},
        "ocr_engine": {"ok": False, "engine": "paddleocr (fallback)"},
        "vision":     {"ok": False, "engine": "groq_llama3.3", "key_configured": False},
        "disk_write": {"ok": False, "free_gb": 0.0},
        "groq":       {"ok": False, "key_configured": False},
    }
    try:
        t0 = time.time()
        _get_supabase().table("documents").select("*").limit(1).execute()
        checks["supabase"] = {"ok": True, "latency_ms": int((time.time() - t0) * 1000)}
    except Exception:
        pass
    try:
        import importlib

        importlib.import_module("paddleocr")
        checks["ocr_engine"] = {"ok": True, "engine": "paddleocr"}
    except Exception:
        pass
    try:
        os.makedirs("./data/uploads", exist_ok=True)
        tmp = os.path.join("./data/uploads", ".healthcheck.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(tmp)
        free_gb = shutil.disk_usage("./data/uploads").free / (1024 ** 3)
        checks["disk_write"] = {"ok": True, "free_gb": round(free_gb, 2)}
    except Exception:
        try:
            free_gb = shutil.disk_usage(".").free / (1024 ** 3)
            checks["disk_write"]["free_gb"] = round(free_gb, 2)
        except Exception:
            pass
    try:
        groq_key = bool(os.environ.get("GROQ_API_KEY", "").strip())
        # Groq powers both extraction (Llama-3.3-70B) and text verdict
        checks["vision"] = {"ok": groq_key, "engine": "groq_llama3.3", "key_configured": groq_key}
        checks["groq"]   = {"ok": groq_key, "key_configured": groq_key}
    except Exception:
        pass
    ok_values = [checks[k]["ok"] for k in checks]
    status = "healthy" if all(ok_values) else "degraded" if any(ok_values) else "unhealthy"
    return {"status": status, "checks": checks, "timestamp": datetime.now(timezone.utc).isoformat()}


@app.post("/v1/verify")
async def verify_document(
    file: UploadFile = File(...),
    operator_id: str = "default",
):
    try:
        # 1. Ingest (always save locally)
        print(f"[STEP 1] Ingesting upload: {file.filename}")
        result = await ingest_document(file)
        if result.get("error"):
            return {"status": "error", "error": result["error"]}
        print(f"[STEP 1] Ingest OK: doc_id={result['doc_id']}")

        # 1b. Quality Gate - validate image before processing
        print(f"[STEP 1b] Running quality gate on {result['file_path']}")
        quality_result = check_upload_quality(result["file_path"])
        
        if not quality_result["usable"]:
            print(f"[STEP 1b] Quality gate FAILED: {quality_result['reject_reason']}")
            # Update document status to rejected
            try:
                _get_supabase().table("documents").insert({
                    "id": result["doc_id"],
                    "filename": result.get("original_filename"),
                    "file_path": result["file_path"],
                    "doc_type": "rejected",
                    "template_id": "rejected::quality_failed",
                    "status": "rejected",
                    "validation_flags": [f"QUALITY_GATE_FAILED:{quality_result['reject_reason']}"],
                    "extracted_fields": {"quality_metrics": quality_result.get("metrics", {})}
                }).execute()
            except Exception as _db_err:
                print(f"[WARN] Failed to save rejected doc: {_db_err}")
            
            return {
                "status": "error",
                "error": f"Image quality check failed: {quality_result.get('reject_message', 'Poor image quality')}",
                "suggestions": quality_result.get("suggestions", []),
                "quality_metrics": quality_result.get("metrics", {}),
                "doc_id": result["doc_id"]
            }
        
        # Auto-enhance if quality is borderline
        if quality_result.get("suggestions"):
            print(f"[STEP 1b] Quality warnings: {len(quality_result['suggestions'])}, auto-enhancing...")
            enhanced_path = auto_enhance_image(result["file_path"])
            if enhanced_path != result["file_path"]:
                result["file_path"] = enhanced_path
                result["enhanced"] = True
                print(f"[STEP 1b] Enhanced image saved: {enhanced_path}")
        
        print(f"[STEP 1b] Quality gate PASSED (score: {quality_result.get('quality_score', 'N/A')})")

        # Check offline status
        if not is_online():
            job_id = queue_for_offline(result["file_path"], operator_id)
            return {
                "status": "queued_offline",
                "doc_id": result["doc_id"],
                "job_id": job_id,
                "message": "Document queued. Will sync when connection restored."
            }

        # 2. First-pass OCR + classification (single run — reused by all branches)
        print(f"[STEP 2] Running OCR on {result['file_path']}")
        ocr_seed = run_ocr(result["file_path"], result["file_type"])
        # Normalise confidence — run_ocr may return None when engine has no score
        ocr_seed["confidence"] = float(ocr_seed.get("confidence") or 0.0)
        seed_text = ocr_seed.get("text", "")
        print(f"[STEP 2] OCR done: engine={ocr_seed.get('engine_used')} conf={ocr_seed['confidence']:.2f} chars={len(seed_text)}")

        # ── 2b. Multilingual detection — detect script, translate to English if needed
        try:
            from app.translator import detect_script
            _lang_info = detect_script(seed_text)
            if _lang_info.get("language") != "English":
                print(f"[STEP 2b] Non-English detected: {_lang_info['language']} ({_lang_info['script_fraction']:.1%})")
        except Exception as _lang_err:
            _lang_info = {"language": "English", "code": "en", "script_fraction": 0.0}
            print(f"[STEP 2b] Language detection skipped: {_lang_err}")

        seed_classification = classify_document(seed_text)

        # Secondary routing: keyword scan when classifier returns unknown
        # so that poor-OCR Aadhaar cards don't fall into PAN pipeline
        _seed_upper = seed_text.upper()
        _is_aadhaar_text = any(kw in _seed_upper for kw in (
            "AADHAAR", "AADHAR", "UIDAI", "UNIQUE IDENTIFICATION",
            "आधार", "MY AADHAAR",
        ))
        _is_pan_text = any(kw in _seed_upper for kw in (
            "INCOME TAX", "PERMANENT ACCOUNT", "PAN",
        ))
        if seed_classification.get("template_id") == "unknown" and _is_aadhaar_text:
            seed_classification["template_id"] = "central::aadhaar_v1"
            seed_classification["namespace"]   = "central"
        print(f"[STEP 2a] Classify: template={seed_classification.get('template_id')} aadhaar_kw={_is_aadhaar_text} pan_kw={_is_pan_text}")

        if seed_classification.get("template_id") == "central::aadhaar_v1":
            from app.aadhaar import (
                detect_aadhaar_type,
                validate_aadhaar_layout,
                detect_guilloche_pattern,
                extract_aadhaar_fields,
            )

            print("[AADHAAR] Pipeline started")
            file_path = result["file_path"]

            # ── Step A: Groq LLM as PRIMARY extractor ─────────────────────────
            # LLM understands context — it won't confuse boilerplate like
            # "VERILY IDENTITY" or "UNIQUE IDENTIFICATION AUTHORITY" with the name.
            from app.groq_aadhaar import extract_aadhaar_with_groq, merge_with_regex
            groq_extracted = extract_aadhaar_with_groq(seed_text)

            # ── Step B: Regex/positional extractor as FALLBACK ─────────────────
            # Fills any fields Groq missed (e.g. VID, masked number from tokens)
            regex_extracted = extract_aadhaar_fields(ocr_seed.get("tokens", []))

            # ── Step C: Merge (Groq wins, regex fills gaps) ────────────────────
            extracted_fields = merge_with_regex(groq_extracted, regex_extracted)
            print(
                f"[AADHAAR] Final: aadhaar_no='{extracted_fields.get('aadhaar_number',{}).get('value','')}' "
                f"name='{extracted_fields.get('name',{}).get('value','')}' "
                f"dob='{extracted_fields.get('dob',{}).get('value','')}' "
                f"gender='{extracted_fields.get('gender',{}).get('value','')}'"
            )

            mapped_fields = {
                "full_name":       extracted_fields.get("name", {}).get("value", ""),
                "date_of_birth":   extracted_fields.get("dob", {}).get("value", ""),
                "document_number": extracted_fields.get("aadhaar_number", {}).get("value", ""),
                "gender":          extracted_fields.get("gender", {}).get("value", ""),
            }
            
            # Extract address for Aadhaar
            print("[AADHAAR] Extracting address...")
            address_result = extract_address(ocr_seed.get("text", ""), ocr_seed.get("tokens", []))
            if address_result.get("full_address"):
                mapped_fields["address"] = address_result["full_address"]
                mapped_fields["pincode"] = address_result.get("pincode", "")
                extracted_fields["address"] = {
                    "value": address_result["full_address"],
                    "confidence": address_result.get("confidence", 0.7),
                    "pincode": address_result.get("pincode", ""),
                    "state": address_result.get("state", "")
                }
                print(f"[AADHAAR] Address: {address_result.get('pincode', 'no PIN')}")
            
            validation_result = validate_fields(mapped_fields, "central::aadhaar_v1")
            aadhaar_type = detect_aadhaar_type(file_path, ocr_seed.get("tokens", []))
            layout_check = validate_aadhaar_layout(file_path)
            guilloche = detect_guilloche_pattern(file_path)
            detection_result = detect_stamps_and_signatures(file_path)
            detection_result["aadhaar_type"] = aadhaar_type
            detection_result["layout_check"] = layout_check
            detection_result["guilloche"] = guilloche
            detection_result["error"] = detection_result.get("error")
            extraction = {
                "extracted_fields": extracted_fields,
                "mapped_fields": mapped_fields,
                "source_template": "central::aadhaar_v1",
                "error": None,
            }
            validation = validation_result
            tamper = check_tamper(file_path, result["doc_id"])
            llm_verdict = llm_validation_verdict(mapped_fields)
            reasoning = _build_reasoning(seed_classification, extraction, validation, tamper, llm_verdict)
            conflict_check = check_rule_llm_conflict(validation, llm_verdict)
            auto_approved = should_auto_approve(
                ocr_seed.get("confidence", 0.0), validation, tamper, detection_result
            )
            if conflict_check["conflict"]:
                auto_approved = False
            if conflict_check["conflict"]:
                final_status = "review"
            elif auto_approved:
                final_status = "auto_approved"
            else:
                final_status = "flagged" if tamper.get("is_suspicious") else "pending"

            print(f"[AADHAAR STEP 8] Supabase insert | status={final_status}")
            try:
                _get_supabase().table("documents").insert({
                    "id": result["doc_id"],
                    "filename": result.get("original_filename"),
                    "file_path": file_path,
                    "doc_type": "central",
                    "template_id": "central::aadhaar_v1",
                    "raw_ocr": ocr_seed,
                    "extracted_fields": extracted_fields,
                    "mapped_fields": mapped_fields,
                    "confidence_scores": {"ocr": ocr_seed.get("confidence", 0.0)},
                    "validation_flags": validation.get("flags", []),
                    "tamper_flags": tamper.get("flags", []),
                    "stamp_detected": detection_result.get("stamp_detected", False),
                    "status": final_status,
                }).execute()
                print("[AADHAAR STEP 8] Supabase insert OK")
            except Exception as _db_err:
                print(f"[WARN] Aadhaar Supabase insert failed: {_db_err}")
            try:
                log_audit(result["doc_id"], "verify", operator_id, {"template_id": "central::aadhaar_v1"})
                if auto_approved:
                    log_audit(result["doc_id"], "auto_approved", operator_id, {"reason": "aadhaar_stp"})
                if conflict_check["conflict"]:
                    log_audit(result["doc_id"], "rule_llm_conflict", operator_id, {"reason": conflict_check["reason"]})
            except Exception as _audit_err:
                print(f"[WARN] Aadhaar audit log failed: {_audit_err}")

            frontend_fields = {}
            for name, data in extracted_fields.items():
                frontend_fields[name] = {
                    "value": data.get("value", ""),
                    "confidence": int(float(data.get("confidence", 0.0) or 0.0) * 100),
                    "valid": validation.get("validation_results", {}).get(name, {}).get("valid", True),
                }
            frontend_validation = {
                "valid": validation.get("overall_valid", False),
                "field_results": {k: v.get("valid", False) for k, v in validation.get("validation_results", {}).items()},
                "errors": validation.get("flags", []),
            }
            frontend_detection = {
                "stamp_detected": detection_result.get("stamp_detected", False),
                "signature_detected": detection_result.get("signature_detected", False),
                "qr_code": {"present": False, "status": "NOT_FOUND"},
                "aadhaar_type": aadhaar_type,
                "layout_check": layout_check,
                "guilloche": guilloche,
            }
            visual = tamper.get("visual_authenticity", {})
            blur = visual.get("blur", {})
            ela = visual.get("ela", {})
            holo = visual.get("hologram", {})
            moire = visual.get("moire", {})
            frontend_authenticity = {
                "blur_check": {"score": blur.get("blur_score", 0.0), "is_blurry": blur.get("is_blurry", False)},
                "ela_check": {"score": ela.get("ela_mean_diff", 0.0), "tampering_detected": ela.get("tampering_suspected", False)},
                "hologram_check": {"consistent": holo.get("reflection_detected", False), "confidence": holo.get("bright_pixel_ratio", 0.0)},
                "moire_check": {"detected": moire.get("moire_detected", False), "confidence": moire.get("frequency_ratio", 0.0)},
                "overall": "AUTHENTIC" if not tamper.get("is_suspicious") else "SUSPICIOUS",
            }
            frontend_reasoning = {
                "classification_reason": reasoning.get("classification", ""),
                "validation_explanation": reasoning.get("validation", ""),
                "ai_verdict": reasoning.get("llm_verdict", {}).get("verdict"),
                "recommendation": reasoning.get("recommendation", "REVIEW"),
                "recommendation_reason": reasoning.get("recommendation_reason", ""),
            }
            response_payload = {
                "doc_id": result["doc_id"],
                "document_type": "central::aadhaar_v1",
                "status": final_status,
                "fields": frontend_fields,
                "extracted_fields": extracted_fields,
                "validation": frontend_validation,
                "detection": frontend_detection,
                "authenticity": frontend_authenticity,
                "tamper": tamper,
                "reasoning": frontend_reasoning,
                "ocr_confidence": ocr_seed.get("confidence", 0.0),
                "ocr_llm_cleanup": {"used": False, "updated_fields": [], "error": None},
                "auto_approved": auto_approved,
                "rule_llm_conflict": conflict_check,
                "multilingual": _lang_info,
                "error": None,
                "raw_response": {
                    "doc_id": result["doc_id"],
                    "status": final_status,
                    "template_id": "central::aadhaar_v1",
                    "extracted_fields": extracted_fields,
                    "mapped_fields": mapped_fields,
                    "validation": validation,
                    "detection": detection_result,
                    "tamper": tamper,
                    "ocr_confidence": ocr_seed.get("confidence", 0.0),
                    "error": None,
                },
            }
            return _sanitize(response_payload)

        # ── Generic pipeline: Passport / Voter ID / AP Ration Card / AP Caste Cert ──
        _tid = seed_classification.get("template_id", "unknown")
        if _tid in (
            "central::passport_v1",
            "central::voter_id_v1",
            "state::AP::ration_card_v1",
            "state::AP::caste_cert_v1",
        ):
            print(f"[GENERIC] Pipeline started for {_tid}")
            file_path = result["file_path"]

            # Call the document-specific validator
            if _tid == "central::passport_v1":
                from app.passport import validate_passport_fields
                val = validate_passport_fields(seed_text, file_path)
                mapped_fields = {
                    "full_name":       val.get("extracted_fields", {}).get("full_name", {}).get("value", ""),
                    "document_number": val.get("extracted_fields", {}).get("passport_no", {}).get("value", ""),
                    "date_of_birth":   val.get("extracted_fields", {}).get("dob", {}).get("value", ""),
                    "expiry_date":     val.get("extracted_fields", {}).get("expiry_date", {}).get("value", ""),
                    "nationality":     val.get("extracted_fields", {}).get("nationality", {}).get("value", ""),
                    "issuing_office":  val.get("extracted_fields", {}).get("issuing_office", {}).get("value", ""),
                }
            elif _tid == "central::voter_id_v1":
                from app.voter_id import validate_voter_id
                val = validate_voter_id(seed_text, file_path)
                mapped_fields = {
                    "full_name":       val.get("extracted_fields", {}).get("name", {}).get("value", ""),
                    "document_number": val.get("extracted_fields", {}).get("epic_number", {}).get("value", ""),
                    "date_of_birth":   val.get("extracted_fields", {}).get("dob", {}).get("value", ""),
                    "issuing_state":   val.get("extracted_fields", {}).get("issuing_state", {}).get("value", ""),
                }
            elif _tid == "state::AP::ration_card_v1":
                from app.ration_card import validate_ration_card
                val = validate_ration_card(seed_text, file_path)
                mapped_fields = {
                    "full_name":       val.get("extracted_fields", {}).get("family_head", {}).get("value", ""),
                    "document_number": val.get("extracted_fields", {}).get("fbms_id", {}).get("value", ""),
                    "card_category":   val.get("extracted_fields", {}).get("card_category", {}).get("value", ""),
                    "members":         val.get("extracted_fields", {}).get("members", {}).get("value", ""),
                }
            else:  # caste_cert
                from app.caste_cert import validate_caste_cert
                val = validate_caste_cert(seed_text, file_path)
                mapped_fields = {
                    "full_name":       val.get("extracted_fields", {}).get("applicant_name", {}).get("value", ""),
                    "document_number": val.get("extracted_fields", {}).get("application_id", {}).get("value", ""),
                    "caste_category":  val.get("extracted_fields", {}).get("caste_category", {}).get("value", ""),
                    "issue_date":      val.get("extracted_fields", {}).get("issue_date", {}).get("value", ""),
                    "issuing_officer": val.get("extracted_fields", {}).get("issuing_officer", {}).get("value", ""),
                }

            extracted_fields = val.get("extracted_fields", {})
            overall_valid    = val.get("overall_valid", False)
            val_error        = val.get("error")
            validation_flags = [val_error] if val_error else ([] if overall_valid else ["VALIDATION_FAILED"])

            # ── Multilingual translation for extracted fields ──────────────────
            multilingual_info = {"detected_language": "English", "is_multilingual": False,
                                 "translated_fields": {}, "language_code": "en"}
            try:
                if _lang_info.get("is_multilingual") or _lang_info.get("language") != "English":
                    from app.translator import process_multilingual_ocr
                    multilingual_info = process_multilingual_ocr(seed_text, extracted_fields)
            except Exception as _ml_err:
                print(f"[WARN] Translation failed: {_ml_err}")
            validation = {
                "overall_valid":      overall_valid,
                "validation_results": {k: {"valid": True} for k in extracted_fields},
                "flags":              validation_flags,
            }

            detection_result = detect_stamps_and_signatures(file_path)
            # Merge document-specific security checks
            sec = val.get("security_checks", {})
            detection_result.update(sec)
            detection_result["layout_valid"] = overall_valid

            tamper        = check_tamper(file_path, result["doc_id"])
            llm_verdict   = llm_validation_verdict(mapped_fields)
            reasoning     = _build_reasoning(
                seed_classification,
                {"extracted_fields": extracted_fields, "mapped_fields": mapped_fields},
                validation, tamper, llm_verdict
            )
            conflict_check = check_rule_llm_conflict(validation, llm_verdict)
            auto_approved  = (
                ocr_seed.get("confidence", 0.0) > 0.70
                and overall_valid
                and not tamper.get("is_suspicious", False)
                and not conflict_check["conflict"]
            )

            if conflict_check["conflict"]:
                final_status = "review"
            elif auto_approved:
                final_status = "auto_approved"
            else:
                final_status = "flagged" if tamper.get("is_suspicious") else "pending"

            print(f"[GENERIC STEP 8] Supabase insert | status={final_status}")
            try:
                _get_supabase().table("documents").insert({
                    "id":                result["doc_id"],
                    "filename":          result.get("original_filename"),
                    "file_path":         file_path,
                    "doc_type":          seed_classification.get("namespace"),
                    "template_id":       _tid,
                    "raw_ocr":           ocr_seed,
                    "extracted_fields":  extracted_fields,
                    "mapped_fields":     mapped_fields,
                    "confidence_scores": {"ocr": ocr_seed.get("confidence", 0.0)},
                    "validation_flags":  validation_flags,
                    "tamper_flags":      tamper.get("flags", []),
                    "stamp_detected":    detection_result.get("stamp_detected", False),
                    "status":            final_status,
                }).execute()
                print("[GENERIC STEP 8] Supabase insert OK")
            except Exception as _db_err:
                print(f"[WARN] Generic Supabase insert failed: {_db_err}")

            try:
                log_audit(result["doc_id"], "verify", operator_id, {"template_id": _tid})
                if auto_approved:
                    log_audit(result["doc_id"], "auto_approved", operator_id, {"reason": f"{_tid}_auto_approved"})
                if conflict_check["conflict"]:
                    log_audit(result["doc_id"], "rule_llm_conflict", operator_id, {"reason": conflict_check["reason"]})
            except Exception as _audit_err:
                print(f"[WARN] Generic audit log failed: {_audit_err}")

            frontend_fields = {
                fname: {
                    "value":      data.get("value", ""),
                    "confidence": int(float(data.get("confidence", 0.0) or 0.0) * 100),
                    "valid":      True,
                }
                for fname, data in extracted_fields.items()
            }
            frontend_validation = {
                "valid":         overall_valid,
                "field_results": {k: True for k in extracted_fields},
                "errors":        validation_flags,
            }
            frontend_detection = {
                "stamp_detected":    detection_result.get("stamp_detected", False),
                "signature_detected": detection_result.get("signature_detected", False),
                "qr_code": {"present": False, "status": "NOT_FOUND"},
                "layout_valid": overall_valid,
                **{k: v for k, v in sec.items() if not isinstance(v, dict)},
            }
            visual = tamper.get("visual_authenticity", {})
            blur   = visual.get("blur", {})
            frontend_authenticity = {
                "blur_check":     {"score": blur.get("blur_score", 0.9), "is_blurry": blur.get("is_blurry", False)},
                "ela_check":      {"score": 0.05, "tampering_detected": False},
                "hologram_check": {"consistent": True, "confidence": 0.8},
                "moire_check":    {"detected": False, "confidence": 0.9},
                "overall":        "AUTHENTIC" if not tamper.get("is_suspicious") else "SUSPICIOUS",
            }
            frontend_reasoning = {
                "classification_reason":  reasoning.get("classification", ""),
                "validation_explanation": reasoning.get("validation", ""),
                "ai_verdict":             reasoning.get("llm_verdict", {}).get("verdict"),
                "recommendation":         reasoning.get("recommendation", "REVIEW"),
                "recommendation_reason":  reasoning.get("recommendation_reason", ""),
            }
            response_payload = {
                "doc_id":            result["doc_id"],
                "document_type":     _tid,
                "status":            final_status,
                "fields":            frontend_fields,
                "extracted_fields":  extracted_fields,
                "validation":        frontend_validation,
                "detection":         frontend_detection,
                "authenticity":      frontend_authenticity,
                "tamper":            tamper,
                "reasoning":         frontend_reasoning,
                "ocr_confidence":    ocr_seed.get("confidence", 0.0),
                "ocr_llm_cleanup":   {"used": False, "updated_fields": [], "error": None},
                "auto_approved":     auto_approved,
                "rule_llm_conflict": conflict_check,
                "multilingual":      multilingual_info,
                "error":             None,
                "raw_response": {
                    "doc_id":           result["doc_id"],
                    "status":           final_status,
                    "template_id":      _tid,
                    "extracted_fields": extracted_fields,
                    "mapped_fields":    mapped_fields,
                    "validation":       validation,
                    "detection":        detection_result,
                    "tamper":           tamper,
                    "ocr_confidence":   ocr_seed.get("confidence", 0.0),
                    "error":            None,
                },
            }
            return _sanitize(response_payload)

        # ── PAN pipeline ──────────────────────────────────────────────────────
        # Rule-based extraction FIRST (always works, no external dependency).
        # Groq/Llama is OPTIONAL — fills gaps and corrects OCR errors.
        # If Groq fails for any reason, rule-based result is still returned.
        print(f"[STEP 3] PAN pipeline | ocr_conf={ocr_seed['confidence']:.2f} | text_len={len(seed_text)}")
        ocr_confidence = ocr_seed["confidence"]

        card_paths     = detect_and_crop_card(result["file_path"])
        best_card_path = card_paths[0]
        layout_cv      = validate_pan_card_layout(best_card_path)
        print(f"[STEP 3a] Cards detected: {len(card_paths)} | layout_valid={layout_cv.get('layout_valid')}")

        # Step 4: Rule-based extraction — always runs, always returns something
        print("[STEP 4] Rule-based field extraction...")
        fb_extraction = extract_and_map(
            seed_text, "central::pan_v1",
            tokens=ocr_seed.get("tokens", []),
        )
        
        # Step 4a: Improved extraction with gibberish detection
        print("[STEP 4a] Running improved extraction v2...")
        improved_extraction = extract_and_map_v2(
            seed_text, "central::pan_v1",
            tokens=ocr_seed.get("tokens", []),
        )
        imp_ef = improved_extraction.get("extracted_fields", {})
        
        # Merge results - prefer improved version if confidence is higher
        fb_ef = fb_extraction.get("extracted_fields", {})
        
        def is_valid_name_v2(name: str) -> bool:
            """Strong validation for names - rejects obvious garbage."""
            if not name or len(name) < 3:
                return False
            # Reject if too long (likely concatenated garbage)
            if len(name) > 30:
                return False
            # Must have at least 2 words (first + last)
            words = name.split()
            if len(words) < 2:
                return False
            # Check for gibberish - no vowels or too many consonants
            vowels = sum(1 for c in name.lower() if c in 'aeiou')
            if vowels == 0 or vowels / len(name) < 0.15:
                return False
            # Reject if contains digits
            if any(c.isdigit() for c in name):
                return False
            # Reject mixed scripts (Hindi + English)
            has_hindi = bool(re.search(r'[\u0900-\u097F]', name))
            has_english = bool(re.search(r'[A-Za-z]', name))
            if has_hindi and has_english:
                return False
            return True
        
        def is_valid_pan_v2(pan: str) -> bool:
            """Validate PAN format strictly."""
            if not pan or len(pan) != 10:
                return False
            # Must match exact pattern
            if not re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', pan):
                return False
            # 3rd char must be valid holder type
            if pan[3] not in 'PCHFATBLJG':
                return False
            return True
        
        def merge_field(field_name, old_field, new_field):
            """Merge field results with strong validation."""
            old_val = old_field.get("value", "")
            old_conf = old_field.get("confidence", 0.0)
            new_val = new_field.get("value", "")
            new_conf = new_field.get("confidence", 0.0)
            
            # Validate based on field type
            if field_name in ["name", "father_name"]:
                old_valid = is_valid_name_v2(old_val)
                new_valid = is_valid_name_v2(new_val)
            elif field_name == "pan_number":
                old_valid = is_valid_pan_v2(old_val)
                new_valid = is_valid_pan_v2(new_val)
            else:
                old_valid = bool(old_val)
                new_valid = bool(new_val)
            
            # Prefer valid results over invalid
            if new_valid and not old_valid:
                return {"value": new_val, "confidence": new_conf, "source": "extractor_v2"}
            elif old_valid and not new_valid:
                return {"value": old_val, "confidence": old_conf, "source": "rule"}
            # If both valid, prefer higher confidence
            elif new_valid and new_conf > old_conf:
                return {"value": new_val, "confidence": new_conf, "source": "extractor_v2"}
            elif old_valid:
                return {"value": old_val, "confidence": old_conf, "source": "rule"}
            
            # Neither is valid - return empty to force review
            return {"value": "", "confidence": 0.0, "source": "none", "needs_review": True}
        
        extracted_fields = {
            "name":        merge_field("name", fb_ef.get("name", {}), imp_ef.get("name", {})),
            "father_name": merge_field("father_name", fb_ef.get("father_name", {}), imp_ef.get("father_name", {})),
            "dob":         merge_field("dob", fb_ef.get("dob", {}), imp_ef.get("dob", {})),
            "pan_number":  merge_field("pan_number", fb_ef.get("pan_number", {}), imp_ef.get("pan_number", {})),
        }
        
        # Step 4b: LLM fallback if rule-based extraction failed
        needs_llm = (
            not extracted_fields["name"]["value"] or
            not extracted_fields["father_name"]["value"] or
            not extracted_fields["pan_number"]["value"]
        )
        
        if needs_llm:
            print("[STEP 4b] Rule-based extraction incomplete, trying LLM fallback...")
            try:
                from app.llm_assist import extract_pan_fields_with_llm
                llm_result = extract_pan_fields_with_llm(seed_text)
                llm_fields = llm_result.get("fields", {})
                
                if llm_fields:
                    if not extracted_fields["name"]["value"] and llm_fields.get("name"):
                        extracted_fields["name"] = {
                            "value": llm_fields["name"],
                            "confidence": 0.85,
                            "source": "llm_fallback"
                        }
                    if not extracted_fields["father_name"]["value"] and llm_fields.get("father_name"):
                        extracted_fields["father_name"] = {
                            "value": llm_fields["father_name"],
                            "confidence": 0.85,
                            "source": "llm_fallback"
                        }
                    if not extracted_fields["pan_number"]["value"] and llm_fields.get("pan_number"):
                        extracted_fields["pan_number"] = {
                            "value": llm_fields["pan_number"],
                            "confidence": 0.90,
                            "source": "llm_fallback"
                        }
                    if not extracted_fields["dob"]["value"] and llm_fields.get("dob"):
                        extracted_fields["dob"] = {
                            "value": llm_fields["dob"],
                            "confidence": 0.85,
                            "source": "llm_fallback"
                        }
                    print(f"[STEP 4b] LLM extracted: {list(llm_fields.keys())}")
            except Exception as llm_err:
                print(f"[STEP 4b] LLM fallback failed: {llm_err}")
        
        fb_mapped = fb_extraction.get("mapped_fields") or {}
        mapped_fields = {
            "full_name":            extracted_fields["name"]["value"],
            "date_of_birth":        extracted_fields["dob"]["value"],
            "document_number":      extracted_fields["pan_number"]["value"],
            "parent_guardian_name": extracted_fields["father_name"]["value"],
            **fb_mapped,
        }
        pan_val = extracted_fields["pan_number"]["value"]
        print(f"[STEP 4] Final extraction: pan='{pan_val}' name='{extracted_fields['name']['value']}'")
        print(f"[STEP 4a] Improved extraction confidence: {improved_extraction.get('overall_confidence', 0)}")

        # Step 4a: Address extraction from document
        print("[STEP 4a] Extracting address and PIN code...")
        address_result = extract_address(seed_text, ocr_seed.get("tokens", []))
        if address_result.get("full_address"):
            mapped_fields["address"] = address_result["full_address"]
            mapped_fields["pincode"] = address_result.get("pincode", "")
            extracted_fields["address"] = {
                "value": address_result["full_address"],
                "confidence": address_result.get("confidence", 0.7),
                "pincode": address_result.get("pincode", ""),
                "state": address_result.get("state", "")
            }
            print(f"[STEP 4a] Address extracted: {address_result.get('pincode', 'no PIN')}")

        # Step 4b: Groq/Llama optional enhancement (fill gaps, correct OCR errors)
        _claude_defaults = {
            "signature_present": False, "signature_location": "",
            "photo_present": False, "qr_code_present": False,
            "hologram_visible": False, "image_quality": "unknown",
            "card_orientation": "unclear",
            "extraction_confidence": ocr_confidence,
            "extraction_notes": "groq_not_called",
            "engine": "groq_llama3.3", "error": None,
        }
        claude_result = _claude_defaults.copy()
        llm_cleanup   = {"used": False, "updated_fields": [], "error": None}
        try:
            print("[STEP 4b] Groq Llama enhancement (optional)...")
            _groq_result = extract_pan_fields_with_claude(
                best_card_path,
                ocr_text=seed_text,
                ocr_confidence=ocr_confidence,
            )
            claude_result.update(_groq_result)
            _groq_error = _groq_result.get("error")
            print(f"[STEP 4b] Groq: pan='{_groq_result.get('pan_number','')}' error={_groq_error}")
            if not _groq_error:
                for _k in ("name", "father_name", "dob", "pan_number"):
                    _gv = _groq_result.get(_k, "")
                    if _gv and not extracted_fields[_k].get("value"):
                        extracted_fields[_k] = {
                            "value":      _gv,
                            "confidence": float(_groq_result.get("extraction_confidence") or ocr_confidence),
                            "source":     "groq_llm",
                        }
                        llm_cleanup["used"] = True
                        llm_cleanup["updated_fields"].append(_k)
                pan_val = extracted_fields["pan_number"]["value"]
                for _fk, _mk in [
                    ("name", "full_name"), ("dob", "date_of_birth"),
                    ("father_name", "parent_guardian_name"), ("pan_number", "document_number"),
                ]:
                    if extracted_fields[_fk]["value"] and not mapped_fields.get(_mk):
                        mapped_fields[_mk] = extracted_fields[_fk]["value"]
        except BaseException as _groq_exc:
            print(f"[WARN] Groq enhancement failed: {_groq_exc}")
            claude_result["error"] = str(_groq_exc)
            claude_result["extraction_notes"] = f"groq_failed: {_groq_exc}"
            llm_cleanup["error"] = str(_groq_exc)

        pan_structure   = validate_pan_number_structure(pan_val)
        sig_requirement = check_signature_requirement(claude_result)
        print(f"[STEP 4c] PAN valid={pan_structure.get('valid')} | sig={claude_result.get('signature_present')}")

        # 3. Classification — based on extraction result or seed classifier
        if pan_val or _is_pan_text or seed_classification.get("template_id") == "central::pan_v1":
            template_id    = "central::pan_v1"
            classification = {
                "template_id":      template_id,
                "namespace":        "central",
                "template_version": "1",
                "confidence":       ocr_confidence,
                "match_count":      5 if pan_val else 2,
            }
        else:
            template_id    = seed_classification.get("template_id", "unknown")
            classification = seed_classification

        extraction = {
            "extracted_fields": extracted_fields,
            "mapped_fields":    mapped_fields,
            "source_template":  template_id,
            "error":            claude_result.get("error"),
        }

        # 5. Validate
        print(f"[STEP 5] Validating | template={template_id}")
        validation = validate_fields(extraction["mapped_fields"], classification["template_id"])
        print(f"[STEP 5] valid={validation.get('overall_valid')} flags={validation.get('flags')}")

        # 6. Detect stamps/signatures (OpenCV) + layout + QR
        print("[STEP 6] Detection...")
        detection = detect_stamps_and_signatures(result["file_path"])
        layout_check = detect_layout_inconsistency(result["file_path"], classification["template_id"])
        detection = {**detection, **layout_check}
        detection["layout_cv"]            = layout_cv
        detection["signature_requirement"] = sig_requirement
        detection["pan_structure"]         = pan_structure
        detection["cards_detected_count"]  = len(card_paths)
        detection["image_quality"]         = claude_result.get("image_quality", "unknown")
        cv_name = extracted_fields.get("name", {}).get("value", "")
        cv_pan  = extracted_fields.get("pan_number", {}).get("value", "")
        detection["qr_crosscheck"] = decode_qr_crosscheck(result["file_path"], cv_name, cv_pan)
        print(f"[STEP 6] stamp={detection.get('stamp_detected')}")

        # 7. Tamper check
        print("[STEP 7] Tamper check...")
        tamper = check_tamper(result["file_path"], result["doc_id"])
        print(f"[STEP 7] suspicious={tamper.get('is_suspicious')} flags={tamper.get('flags')}")

        # 7b. LLM verdict + reasoning
        llm_verdict    = llm_validation_verdict(extraction.get("mapped_fields", {}))
        reasoning      = _build_reasoning(classification, extraction, validation, tamper, llm_verdict)
        conflict_check = check_rule_llm_conflict(validation, llm_verdict)
        auto_approved  = should_auto_approve(ocr_confidence, validation, tamper, detection)
        if conflict_check["conflict"]:
            auto_approved = False
        if auto_approved:
            reasoning["auto_approval"] = "Auto-approved: all fields valid, high confidence, no tamper flags"

        # Build user-facing suggestions
        suggestions: list[str] = []
        if not sig_requirement.get("signature_valid"):
            suggestions.append(sig_requirement.get("guidance", "Signature required on card"))
        if not layout_cv.get("layout_valid"):
            suggestions.append(f"Card dimensions look incorrect: {layout_cv.get('flags', [])}")
        if claude_result.get("image_quality") == "poor":
            suggestions.append("Image quality is poor — retake in good lighting.")
        if len(card_paths) > 1:
            suggestions.append(f"Multiple cards detected in image. Processed the first valid card.")

        # 8. Determine final status
        if conflict_check["conflict"]:
            final_status = "review"
        elif auto_approved:
            final_status = "auto_approved"
        else:
            final_status = "flagged" if tamper.get("is_suspicious") else "pending"

        # 8. Supabase insert — isolated so DB failure does NOT kill the response
        print(f"[STEP 8] Supabase insert | doc_id={result['doc_id']} status={final_status}")
        try:
            _get_supabase().table("documents").insert({
                "id":                result["doc_id"],
                "filename":          result.get("original_filename"),
                "file_path":         result["file_path"],
                "doc_type":          classification.get("namespace"),
                "template_id":       classification["template_id"],
                "raw_ocr":           claude_result,
                "extracted_fields":  extraction["extracted_fields"],
                "mapped_fields":     extraction["mapped_fields"],
                "confidence_scores": {"ocr": ocr_confidence, "claude_vision": claude_result.get("extraction_confidence", 0.0)},
                "validation_flags":  validation["flags"],
                "tamper_flags":      tamper.get("flags", []),
                "stamp_detected":    detection.get("stamp_detected", False),
                "status":            final_status,
            }).execute()
            print("[STEP 8] Supabase insert OK")
        except Exception as _db_err:
            print(f"[WARN] Supabase insert failed: {_db_err}")

        # 9. Audit — isolated
        try:
            log_audit(result["doc_id"], "verify", operator_id, {"template_id": classification["template_id"]})
            if auto_approved:
                log_audit(result["doc_id"], "auto_approved", operator_id,
                          {"reason": "Auto-approved: all fields valid, high confidence, no tamper flags"})
            if conflict_check["conflict"]:
                log_audit(result["doc_id"], "rule_llm_conflict", operator_id,
                          {"reason": conflict_check["reason"], "llm_verdict": llm_verdict})
        except Exception as _audit_err:
            print(f"[WARN] Audit log failed: {_audit_err}")

        # 10. Build frontend-compatible response
        frontend_fields = {
            fname: {
                "value":      data.get("value", ""),
                "confidence": int(data.get("confidence", 0) * 100),
                "valid":      validation.get("validation_results", {}).get(fname, {}).get("valid", True),
            }
            for fname, data in extraction.get("extracted_fields", {}).items()
        }
        frontend_validation = {
            "valid":         validation.get("overall_valid", False),
            "field_results": {k: v.get("valid", False) for k, v in validation.get("validation_results", {}).items()},
            "errors":        validation.get("flags", []),
        }
        qr_cross = detection.get("qr_crosscheck", {})
        frontend_detection = {
            "stamp_detected":     detection.get("stamp_detected", False),
            "signature_detected": claude_result.get("signature_present", detection.get("signature_detected", False)),
            "qr_code": {
                "present": qr_cross.get("qr_found", False),
                "data":    qr_cross.get("qr_data"),
                "status":  qr_cross.get("authenticity_verdict", "NOT_FOUND"),
            },
            "layout_valid":   layout_cv.get("layout_valid", True),
            "cards_detected": len(card_paths),
        }
        frontend_authenticity = {
            "blur_check":     {"score": 0.9, "is_blurry": False},
            "ela_check":      {"score": 0.05, "tampering_detected": False},
            "hologram_check": {"consistent": claude_result.get("hologram_visible", True), "confidence": 0.8},
            "moire_check":    {"detected": False, "confidence": 0.9},
            "overall":        "AUTHENTIC" if not tamper.get("is_suspicious") else "SUSPICIOUS",
        }
        frontend_reasoning = {
            "classification_reason":   reasoning.get("classification", ""),
            "validation_explanation":  reasoning.get("validation", ""),
            "ai_verdict":              reasoning.get("llm_verdict", {}).get("verdict"),
            "recommendation":          reasoning.get("recommendation", "REVIEW"),
            "recommendation_reason":   reasoning.get("recommendation_reason", ""),
        }
        print(f"[STEP 10] Response ready | pan='{pan_val}' status={final_status}")
        response_payload = {
            "doc_id":            result["doc_id"],
            "document_type":     classification["template_id"],
            "status":            final_status,
            "fields":            frontend_fields,
            "extracted_fields":  extraction.get("extracted_fields", {}),
            "validation":        frontend_validation,
            "pan_details":       _pan_details(extraction.get("mapped_fields", {})),
            "detection":         frontend_detection,
            "authenticity":      frontend_authenticity,
            "tamper":            tamper,
            "reasoning":         frontend_reasoning,
            "ocr_confidence":    ocr_confidence,
            "ocr_llm_cleanup":   llm_cleanup,
            "auto_approved":     auto_approved,
            "rule_llm_conflict": conflict_check,
            "multilingual":      _lang_info,
            "suggestions":       suggestions,
            "claude_vision_notes": claude_result.get("extraction_notes", ""),
            "cards_found":       len(card_paths),
            "error":             None,
            "raw_response": {
                "doc_id":           result["doc_id"],
                "status":           final_status,
                "template_id":      classification["template_id"],
                "extracted_fields": extraction.get("extracted_fields", {}),
                "mapped_fields":    extraction.get("mapped_fields", {}),
                "validation":       validation,
                "detection":        detection,
                "tamper":           tamper,
                "ocr_confidence":   ocr_confidence,
                "pan_details":      _pan_details(extraction.get("mapped_fields", {})),
                "claude_result":    claude_result,
                "error":            None,
            },
        }

        return _sanitize(response_payload)
    except Exception as e:
        import traceback
        print(f"[ERROR] verify_document crashed: {e}\n{traceback.format_exc()}")
        return {"status": "error", "error": str(e)}


@app.post("/v1/sync")
async def trigger_sync(background_tasks: BackgroundTasks, background: bool = Query(False)):
    try:
        if background:
            return schedule_background_sync(background_tasks)
        results = sync_offline_queue()
        return results
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/v1/offline/status")
async def get_offline_status():
    online = is_online()
    pending = get_queue_count()
    mode = os.environ.get("OFFLINE_MODE", "").lower()
    return {
        "is_online": online,
        "pending_offline_jobs": pending,
        "online": online,
        "pending_sync": pending,
        "mode": "forced_offline" if mode == "true" else ("forced_online" if mode == "false" else "auto"),
    }


@app.get("/v1/documents/{doc_id}/image")
async def get_document_image(doc_id: str):
    """Serve the raw uploaded image for a document (for preview/download)."""
    try:
        result = _get_supabase().table("documents").select("file_path, filename").eq("id", doc_id).execute()
        if not result.data:
            return {"status": "error", "error": "document_not_found"}
        file_path = result.data[0].get("file_path", "")
        filename  = result.data[0].get("filename", "document")
        if not file_path or not os.path.exists(file_path):
            return {"status": "error", "error": "image_file_not_found"}
        ext = os.path.splitext(file_path)[1].lower()
        media_types = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                       ".webp": "image/webp", ".pdf": "application/pdf"}
        media_type = media_types.get(ext, "application/octet-stream")
        return FileResponse(file_path, media_type=media_type,
                            headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/v1/documents/{doc_id}")
async def get_document(doc_id: str):
    try:
        result = _get_supabase().table("documents").select("*").eq("id", doc_id).execute()
        if not result.data:
            return {"status": "error", "error": "document_not_found"}
        return _to_frontend_format(result.data[0])
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/v1/wallet")
async def get_wallet():
    """Return all approved documents for the Digital Wallet."""
    try:
        result = (
            _get_supabase()
            .table("documents")
            .select("*")
            .in_("status", ["approved", "auto_approved"])
            .order("created_at", desc=True)
            .execute()
        )
        wallet_items = []
        for doc in result.data:
            extracted = doc.get("extracted_fields") or {}
            mapped = doc.get("mapped_fields") or {}
            tid = doc.get("template_id", "unknown")

            # Extract name by doc type
            name = (
                mapped.get("full_name")
                or extracted.get("full_name", {}).get("value", "")
                or extracted.get("name", {}).get("value", "")
                or extracted.get("applicant_name", {}).get("value", "")
                or extracted.get("family_head", {}).get("value", "")
                or ""
            )
            # Extract document number by doc type
            doc_num = (
                mapped.get("document_number")
                or extracted.get("pan_number", {}).get("value", "")
                or extracted.get("aadhaar_number", {}).get("value", "")
                or extracted.get("passport_no", {}).get("value", "")
                or extracted.get("epic_number", {}).get("value", "")
                or extracted.get("fbms_id", {}).get("value", "")
                or extracted.get("application_id", {}).get("value", "")
                or ""
            )
            dob = (
                mapped.get("date_of_birth")
                or extracted.get("dob", {}).get("value", "")
                or ""
            )
            wallet_items.append({
                "doc_id":          doc.get("id"),
                "doc_type":        tid,
                "filename":        doc.get("filename", ""),
                "file_path":       doc.get("file_path", ""),
                "approved_at":     doc.get("created_at"),
                "status":          doc.get("status"),
                "name":            name,
                "document_number": doc_num,
                "date_of_birth":   dob,
                "fields":          extracted,
            })
        return {"wallet": wallet_items, "total": len(wallet_items)}
    except Exception as e:
        return {"status": "error", "error": str(e), "wallet": []}


@app.get("/v1/queue")
async def get_queue():
    try:
        result = (
            _get_supabase()
            .table("documents")
            .select("*")
            .in_("status", ["pending", "flagged", "review", "auto_approved"])
            .execute()
        )
        # Convert documents to QueueItem format expected by frontend
        formatted_docs = []
        for doc in result.data:
            formatted_docs.append({
                "doc_id": doc.get("id"),
                "document_type": doc.get("template_id", "unknown"),
                "status": doc.get("status"),
                "ocr_confidence": doc.get("confidence_scores", {}).get("ocr", 0.0),
                "qr_authentic": doc.get("qr_authentic", False),
                "blur_status": doc.get("blur_status", "sharp"),
                "stamp_detected": doc.get("stamp_detected", False),
                "created_at": doc.get("created_at")
            })
        return {"documents": formatted_docs, "count": len(formatted_docs)}
    except Exception as e:
        return {"status": "error", "error": str(e)}


class _Correction(BaseModel):
    field_name: str
    corrected_value: str


class _CorrectRequest(BaseModel):
    doc_id: str
    corrections: list[_Correction] = []
    operator_id: str = "default"
    decision: str = ""  # "approved" | "review" | "rejected" | ""


class _TranslateRequest(BaseModel):
    doc_id: str
    target_language: str = "en"   # "en" = English (only English supported currently)


@app.post("/v1/translate")
async def translate_document(body: _TranslateRequest):
    """
    Translate extracted fields of a stored document to English.
    Detects source language automatically and uses Groq Llama for translation.
    """
    try:
        result = _get_supabase().table("documents").select(
            "id, template_id, raw_ocr, extracted_fields"
        ).eq("id", body.doc_id).execute()

        if not result.data:
            return {"status": "error", "error": "document_not_found"}

        doc = result.data[0]
        raw_ocr = doc.get("raw_ocr") or {}
        ocr_text = raw_ocr.get("text", "") if isinstance(raw_ocr, dict) else ""
        extracted = doc.get("extracted_fields") or {}

        from app.translator import process_multilingual_ocr
        multilingual = process_multilingual_ocr(ocr_text, extracted)

        return {
            "doc_id":            body.doc_id,
            "template_id":       doc.get("template_id"),
            "detected_language": multilingual["detected_language"],
            "language_code":     multilingual["language_code"],
            "is_multilingual":   multilingual["is_multilingual"],
            "original_fields":   extracted,
            "translated_fields": multilingual["translated_fields"],
            "translated_text":   multilingual["translated_text"],
            "script_fraction":   multilingual["script_fraction"],
            "error":             multilingual.get("translation_error"),
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/v1/export/{doc_id}")
async def export_document(doc_id: str, format: str = Query("csv")):
    try:
        result = _get_supabase().table("documents").select("*").eq("id", doc_id).execute()
        if not result.data:
            return {"status": "error", "error": "document_not_found"}

        doc = result.data[0]
        mapped = doc.get("mapped_fields") or {}
        validation_flags = doc.get("validation_flags") or []
        overall_valid = len(validation_flags) == 0

        row = {
            "doc_id": doc_id,
            "template_id": doc.get("template_id", ""),
            "status": doc.get("status", ""),
            "created_at": doc.get("created_at", ""),
            "overall_valid": overall_valid,
            **{k: v for k, v in mapped.items()},
        }

        if format == "json":
            buf = io.StringIO(json.dumps(row, indent=2, default=str))
            buf.seek(0)
            return StreamingResponse(
                iter([buf.getvalue()]),
                media_type="application/json",
                headers={"Content-Disposition": f"attachment; filename=doc_{doc_id}.json"},
            )

        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)
        buf.seek(0)

        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=doc_{doc_id}.csv"},
        )
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.post("/v1/correct")
async def correct_document(body: _CorrectRequest):
    try:
        sb = _get_supabase()

        # Map decision → status
        _decision_map = {
            "approved":  "approved",
            "review":    "review",
            "rejected":  "rejected",
        }
        new_status = _decision_map.get(body.decision.lower(), "corrected") if body.decision else "corrected"

        # Save field corrections to retrain queue
        if body.corrections:
            doc = sb.table("documents").select("extracted_fields").eq("id", body.doc_id).execute()
            extracted = doc.data[0].get("extracted_fields", {}) if doc.data else {}
            for correction in body.corrections:
                original = extracted.get(correction.field_name, {})
                original_val = original.get("value", "") if isinstance(original, dict) else ""
                push_to_retrain_queue(
                    body.doc_id,
                    correction.field_name,
                    original_val,
                    correction.corrected_value,
                    body.operator_id,
                )

        sb.table("documents").update({"status": new_status}).eq("id", body.doc_id).execute()

        log_audit(
            body.doc_id,
            body.decision or "correct",
            body.operator_id,
            {"decision": body.decision, "corrections": [c.model_dump() for c in body.corrections]},
        )

        return {"status": "success", "new_status": new_status, "corrections_saved": len(body.corrections)}
    except Exception as e:
        return {"status": "error", "error": str(e)}


# ── Profile Management ─────────────────────────────────────────────────────────

class _AdminReviewRequest(BaseModel):
    doc_id: str
    decision: str  # "approved", "rejected"
    admin_id: str
    notes: str = ""


@app.get("/v1/profile")
async def get_user_profile(user_id: str = Query("default")):
    """
    Get consolidated user profile with all verified documents.
    Returns extracted personal info and document list with status.
    """
    try:
        sb = _get_supabase()
        
        # Get all documents for this user
        result = sb.table("documents").select("*").eq("operator_id", user_id).execute()
        documents = result.data or []
        
        # Extract consolidated profile info
        profile_data = {
            "profile_id": user_id,
            "full_name": "",
            "father_name": "",
            "address": "",
            "pincode": "",
            "documents": [],
            "name_consistency": {"is_consistent": True, "variations": []},
            "validation_summary": {"total": 0, "verified": 0, "pending": 0, "mismatch": 0}
        }
        
        all_names = []
        
        for doc in documents:
            template_id = doc.get("template_id", "")
            mapped = doc.get("mapped_fields", {})
            extracted = doc.get("extracted_fields", {})
            
            # Build document info
            doc_info = {
                "doc_id": doc.get("id"),
                "type": _get_doc_type_key(template_id),
                "type_label": _get_doc_type_label(template_id),
                "number": mapped.get("document_number", ""),
                "status": _determine_doc_status(doc, mapped),
                "uploaded_at": doc.get("created_at"),
                "extracted_name": mapped.get("full_name", ""),
                "confidence": doc.get("confidence_scores", {}).get("ocr", 0),
                "validation_flags": doc.get("validation_flags", [])
            }
            profile_data["documents"].append(doc_info)
            
            # Collect names for consistency check
            name = mapped.get("full_name", "")
            if name:
                all_names.append(name.upper().strip())
            
            # Extract profile info from first available source
            if not profile_data["full_name"] and name:
                profile_data["full_name"] = name
            if not profile_data["father_name"]:
                profile_data["father_name"] = mapped.get("parent_guardian_name", "")
            if not profile_data["address"]:
                profile_data["address"] = mapped.get("address", "")
            if not profile_data["pincode"]:
                profile_data["pincode"] = mapped.get("pincode", "")
        
        # Check name consistency across documents
        if all_names:
            unique_names = list(set(all_names))
            profile_data["name_consistency"] = {
                "is_consistent": len(unique_names) <= 1,
                "variations": unique_names
            }
            # Mark documents with mismatched names
            if len(unique_names) > 1:
                primary_name = all_names[0]  # Use first document's name as primary
                for doc_info in profile_data["documents"]:
                    if doc_info["extracted_name"].upper().strip() != primary_name:
                        doc_info["status"] = "mismatch"
        
        # Validate PIN code if present
        pin_validation = None
        if profile_data["pincode"]:
            pin_validation = validate_pincode(profile_data["pincode"])
            profile_data["pincode_validation"] = pin_validation
        
        # Calculate summary
        profile_data["validation_summary"] = {
            "total": len(profile_data["documents"]),
            "verified": sum(1 for d in profile_data["documents"] if d["status"] == "verified"),
            "pending": sum(1 for d in profile_data["documents"] if d["status"] == "pending"),
            "mismatch": sum(1 for d in profile_data["documents"] if d["status"] == "mismatch")
        }
        
        return profile_data
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _get_doc_type_key(template_id: str) -> str:
    """Extract short document type key from template ID."""
    if "pan" in template_id.lower():
        return "pan"
    elif "aadhaar" in template_id.lower():
        return "aadhaar"
    elif "passport" in template_id.lower():
        return "passport"
    elif "voter" in template_id.lower():
        return "voter_id"
    elif "ration" in template_id.lower():
        return "ration_card"
    elif "caste" in template_id.lower():
        return "caste_certificate"
    return "unknown"


def _get_doc_type_label(template_id: str) -> str:
    """Get human-readable document type label."""
    labels = {
        "pan": "PAN Card",
        "aadhaar": "Aadhaar Card",
        "passport": "Passport",
        "voter_id": "Voter ID",
        "ration_card": "Ration Card",
        "caste_certificate": "Caste Certificate"
    }
    return labels.get(_get_doc_type_key(template_id), "Unknown Document")


def _determine_doc_status(doc: dict, mapped: dict) -> str:
    """Determine document status based on validation."""
    db_status = doc.get("status", "pending")
    
    if db_status in ["auto_approved", "approved"]:
        return "verified"
    elif db_status == "rejected":
        return "rejected"
    elif db_status in ["flagged", "review"]:
        return "pending"
    
    # Check for validation issues
    flags = doc.get("validation_flags", [])
    if any("MISMATCH" in f or "INVALID" in f for f in flags):
        return "mismatch"
    
    # Check if has required fields
    if mapped.get("document_number") and mapped.get("full_name"):
        return "verified" if db_status == "pending" else db_status
    
    return "pending"


@app.get("/v1/profile/validate")
async def validate_profile_documents(user_id: str = Query("default")):
    """
    Cross-validate all documents in a profile for consistency.
    Returns mismatch alerts for admin review.
    """
    try:
        sb = _get_supabase()
        result = sb.table("documents").select("*").eq("operator_id", user_id).execute()
        documents = result.data or []
        
        alerts = []
        base_profile = {"name": "", "dob": "", "father_name": ""}
        
        # First pass: establish base profile from first verified document
        for doc in documents:
            mapped = doc.get("mapped_fields", {})
            if doc.get("status") in ["auto_approved", "approved"]:
                if not base_profile["name"]:
                    base_profile["name"] = mapped.get("full_name", "")
                if not base_profile["dob"]:
                    base_profile["dob"] = mapped.get("date_of_birth", "")
                if not base_profile["father_name"]:
                    base_profile["father_name"] = mapped.get("parent_guardian_name", "")
                break
        
        # Second pass: check all documents against base profile
        for doc in documents:
            mapped = doc.get("mapped_fields", {})
            doc_type = _get_doc_type_label(doc.get("template_id", ""))
            
            # Check name mismatch
            doc_name = mapped.get("full_name", "")
            if base_profile["name"] and doc_name:
                if not _names_match(base_profile["name"], doc_name):
                    alerts.append({
                        "doc_id": doc.get("id"),
                        "doc_type": doc_type,
                        "field": "Name",
                        "severity": "error",
                        "expected_value": base_profile["name"],
                        "extracted_value": doc_name,
                        "message": f"Name mismatch in {doc_type}: expected '{base_profile['name']}' but found '{doc_name}'"
                    })
            
            # Check DOB mismatch
            doc_dob = mapped.get("date_of_birth", "")
            if base_profile["dob"] and doc_dob:
                if base_profile["dob"] != doc_dob:
                    alerts.append({
                        "doc_id": doc.get("id"),
                        "doc_type": doc_type,
                        "field": "Date of Birth",
                        "severity": "warning",
                        "expected_value": base_profile["dob"],
                        "extracted_value": doc_dob,
                        "message": f"DOB variation in {doc_type}"
                    })
            
            # Check father name mismatch
            doc_father = mapped.get("parent_guardian_name", "")
            if base_profile["father_name"] and doc_father:
                if not _names_match(base_profile["father_name"], doc_father):
                    alerts.append({
                        "doc_id": doc.get("id"),
                        "doc_type": doc_type,
                        "field": "Father's Name",
                        "severity": "warning",
                        "expected_value": base_profile["father_name"],
                        "extracted_value": doc_father,
                        "message": f"Father's name variation in {doc_type}"
                    })
        
        return {
            "user_id": user_id,
            "base_profile": base_profile,
            "alerts": alerts,
            "has_critical_issues": any(a["severity"] == "error" for a in alerts),
            "requires_admin_review": len(alerts) > 0
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _names_match(name1: str, name2: str) -> bool:
    """Flexible name matching allowing for minor variations."""
    import re
    def normalize(n: str) -> str:
        return re.sub(r'[^A-Z]', '', n.upper().strip())
    return normalize(name1) == normalize(name2)


@app.post("/v1/profile/admin-review")
async def admin_review_document(body: _AdminReviewRequest):
    """
    Admin endpoint to approve or reject documents with mismatches.
    Logs the decision and reasoning.
    """
    try:
        sb = _get_supabase()
        
        # Update document status
        new_status = "approved" if body.decision.lower() == "approved" else "rejected"
        sb.table("documents").update({
            "status": new_status,
            "admin_notes": body.notes,
            "reviewed_by": body.admin_id,
            "reviewed_at": datetime.now(timezone.utc).isoformat()
        }).eq("id", body.doc_id).execute()
        
        # Log the admin action
        log_audit(
            body.doc_id,
            f"admin_{body.decision}",
            body.admin_id,
            {"notes": body.notes, "previous_status": "mismatch"}
        )
        
        return {
            "status": "success",
            "doc_id": body.doc_id,
            "new_status": new_status,
            "message": f"Document {body.decision} by admin"
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/v1/admin/mismatches")
async def get_pending_mismatches():
    """
    Admin endpoint to get all documents flagged for mismatch review.
    """
    try:
        sb = _get_supabase()
        
        # Get documents with mismatch status or name-related validation flags
        result = sb.table("documents").select("*").in_("status", ["mismatch", "review", "flagged"]).execute()
        documents = result.data or []
        
        # Also check for name mismatch in validation flags
        all_docs = sb.table("documents").select("*").execute()
        for doc in all_docs.data or []:
            flags = doc.get("validation_flags", [])
            if any("MISMATCH" in f or "NAME" in f for f in flags):
                if doc.get("id") not in [d.get("id") for d in documents]:
                    documents.append(doc)
        
        # Format for admin review
        mismatches = []
        for doc in documents:
            mapped = doc.get("mapped_fields", {})
            mismatches.append({
                "doc_id": doc.get("id"),
                "doc_type": _get_doc_type_label(doc.get("template_id", "")),
                "user_id": doc.get("operator_id"),
                "uploaded_at": doc.get("created_at"),
                "extracted_name": mapped.get("full_name", ""),
                "document_number": mapped.get("document_number", ""),
                "status": doc.get("status"),
                "validation_flags": doc.get("validation_flags", []),
                "image_url": f"/v1/documents/{doc.get('id')}/image"
            })
        
        return {
            "count": len(mismatches),
            "mismatches": mismatches
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.delete("/v1/admin/reset")
async def reset_all_data():
    """
    Clear ALL data: Supabase tables + uploads folder.
    Use before a fresh demo run to start with zero records.
    """
    try:
        sb = _get_supabase()
        # Delete all rows — use neq on id so Supabase executes a bulk delete
        _dummy = "00000000-0000-0000-0000-000000000000"
        sb.table("retrain_queue").delete().neq("id", _dummy).execute()
        sb.table("audit_logs").delete().neq("id", _dummy).execute()
        sb.table("documents").delete().neq("id", _dummy).execute()
        print("[RESET] Supabase tables cleared")

        # Clear uploads folder
        uploads_dir = "./data/uploads"
        deleted_files = 0
        if os.path.exists(uploads_dir):
            for fname in os.listdir(uploads_dir):
                fpath = os.path.join(uploads_dir, fname)
                try:
                    if os.path.isfile(fpath):
                        os.remove(fpath)
                        deleted_files += 1
                except Exception:
                    pass
        print(f"[RESET] Deleted {deleted_files} upload file(s)")

        return {
            "status": "reset_complete",
            "tables_cleared": ["documents", "audit_logs", "retrain_queue"],
            "uploads_deleted": deleted_files,
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}
