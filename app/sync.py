import os
import json
from supabase import create_client
from fastapi import BackgroundTasks
from app.offline_queue import get_pending_jobs, mark_synced
from app.ocr import run_ocr
from app.classifier import classify_document
from app.extractor import extract_and_map
from app.validator import validate_fields
from app.detector import detect_layout_inconsistency, detect_stamps_and_signatures
from app.tamper import check_tamper
from app.audit import log_audit

def _get_supabase():
    url = os.environ["SUPABASE_URL"]
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", os.environ["SUPABASE_KEY"]).strip()
    return create_client(url, key)

def is_online():
    """Check if system is online (can connect to Supabase)."""
    # For local development without Supabase, set OFFLINE_MODE=false
    offline_mode = os.environ.get("OFFLINE_MODE", "").lower()
    if offline_mode == "true":
        return False
    if offline_mode == "false":
        return True
    
    # Try to connect to Supabase
    try:
        # Check if Supabase is configured
        url = os.environ.get("SUPABASE_URL", "")
        key = os.environ.get("SUPABASE_KEY", "")
        if not url or not key:
            # No Supabase config - assume online for local file-only mode
            return True
        
        # Simple query to check connectivity
        _get_supabase().table("documents").select("count", count="exact").limit(1).execute()
        return True
    except Exception as e:
        print(f"Supabase connection failed (running in offline mode): {e}")
        return False

def sync_offline_queue():
    if not is_online():
        return {"error": "Still offline", "synced": 0, "failed": 0, "pending": len(get_pending_jobs())}
    
    pending_jobs = get_pending_jobs()
    synced = 0
    failed = 0
    
    sb = _get_supabase()
    
    for job in pending_jobs:
        try:
            file_path = job["file_path"]
            job_id = job["id"]
            operator_id = job["operator_id"]
            
            # Reconstruct doc_id from job_id or generate new if needed
            # For simplicity we'll use job_id as the primary key
            
            # Determine file_type (heuristic)
            file_type = "pdf" if file_path.lower().endswith(".pdf") else "image"
            
            # 2. OCR
            ocr_result = run_ocr(file_path, file_type)
            
            # 3. Classify
            classification = classify_document(ocr_result.get("text", ""))
            
            # 4. Extract + map
            extraction = extract_and_map(
                ocr_result.get("text", ""), classification["template_id"]
            )
            
            # 5. Validate
            validation = validate_fields(
                extraction["mapped_fields"], classification["template_id"]
            )
            
            # 6. Detect stamps/signatures
            detection = detect_stamps_and_signatures(file_path)
            layout_check = detect_layout_inconsistency(
                file_path, classification["template_id"]
            )
            detection = {**detection, **layout_check}
            
            # 7. Tamper check
            tamper = check_tamper(file_path, job_id)
            
            # 8. Insert into Supabase
            final_status = "flagged" if tamper.get("is_suspicious") else "pending"
            result_data = {
                "id": job_id,
                "file_path": file_path,
                "doc_type": classification.get("namespace"),
                "template_id": classification["template_id"],
                "raw_ocr": ocr_result,
                "extracted_fields": extraction["extracted_fields"],
                "mapped_fields": extraction["mapped_fields"],
                "confidence_scores": {"ocr": ocr_result.get("confidence")},
                "validation_flags": validation["flags"],
                "tamper_flags": tamper.get("flags", []),
                "stamp_detected": detection.get("stamp_detected", False),
                "status": final_status,
            }
            
            sb.table("documents").insert(result_data).execute()
            
            # 9. Audit
            log_audit(
                job_id,
                "verify_offline_sync",
                operator_id,
                {"template_id": classification["template_id"]},
            )
            
            # 10. Mark synced
            mark_synced(job_id, result_data)
            synced += 1
            
        except Exception as e:
            print(f"Failed to sync job {job['id']}: {str(e)}")
            failed += 1
            
    return {
        "synced": synced,
        "failed": failed,
        "pending": len(get_pending_jobs())
    }


def background_sync_task():
    try:
        if is_online():
            result = sync_offline_queue()
            if result.get("synced", 0) > 0:
                print(f"Auto-sync: {result['synced']} documents synced")
    except Exception as e:
        print(f"Auto-sync error: {e}")


def schedule_background_sync(background_tasks: BackgroundTasks) -> dict:
    background_tasks.add_task(background_sync_task)
    return {"status": "queued"}
