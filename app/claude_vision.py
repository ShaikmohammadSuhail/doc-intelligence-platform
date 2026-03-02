"""
app/claude_vision.py
Groq (Llama-3.3-70B) — primary PAN card extraction engine.

Uses the existing GROQ_API_KEY (already in .env) — no new keys needed.
Pipeline: PaddleOCR extracts raw text → Llama-3.3-70b-versatile parses
structured fields. This handles cases where PaddleOCR extracts text but
struggles with field separation (blue backgrounds, skewed cards, etc.).

Groq (llm_assist.py) is also used for downstream text validation —
both paths share the same GROQ_API_KEY.
"""

import json
import os
import re

import cv2
import numpy as np
from groq import Groq

# ── Constants ─────────────────────────────────────────────────────────────────

_HOLDER_TYPES = {
    "P": "Individual",
    "C": "Company",
    "H": "Hindu Undivided Family (HUF)",
    "F": "Firm/LLP",
    "A": "Association of Persons (AOP)",
    "T": "Trust",
    "B": "Body of Individuals (BOI)",
    "L": "Local Authority",
    "J": "Artificial Juridical Person",
    "G": "Government",
}

# Groq Llama 3.3 text model (text-only — uses OCR text as input)
_LLM_MODEL = "llama-3.3-70b-versatile"

_EXTRACTION_PROMPT = """You are an expert at reading Indian PAN card OCR output and correcting OCR errors.

OCR engines commonly confuse these characters on PAN cards:
  Letters misread as digits: B→8, B→0, D→0, G→6, I→1, L→1, O→0, Q→0, S→5, Z→2
  Digits misread as letters: 0→O, 0→D, 1→I, 1→L, 5→S, 6→G, 8→B
  Spaces inserted mid-word: "MABUSAHEB" → "MABU SAHEB"

PAN Card Layout (use this to identify fields in the OCR text):
- Header lines (IGNORE for name/father): "Income Tax Department", "Govt of India", "Permanent Account Number"
- PAN Number: 10-char code format AAAAA9999A (5 uppercase letters, 4 digits, 1 uppercase letter)
  * Position 4 must be a holder type: P=Individual, C=Company, H=HUF, F=Firm, A=AOP, T=Trust
  * CORRECT OCR errors: if you see "0NMPS4325D" and position 1 is a digit, try replacing with B/D/O
  * ALWAYS try to recover the PAN — do NOT leave empty just because first character looks like a digit
- Name: person's full name (2-4 uppercase words) — appears AFTER the PAN number in the card layout
- Father's Name: full name below Name — merge OCR-split words (e.g., "MABU SAHEB" → "MABUSAHEB")
- Date of Birth: DD/MM/YYYY — look for 8-digit date pattern with separators
- If OCR is garbled but you can confidently reconstruct a field, return the corrected value

STRICT RULES:
1. Name and Father's Name are PERSONAL names only — never "Income Tax Department" or "Govt of India"
2. For PAN: try ALL common OCR substitutions (0↔B, 0↔O, 1↔I) before giving up
3. Return the best guess — do NOT leave fields empty if you can make a reasonable inference
4. set extraction_confidence based on how certain you are (0.0=guessing, 1.0=certain)

OCR TEXT:
{ocr_text}

Return ONLY a valid JSON object with exactly these fields:
{{
  "pan_number": "corrected 10-char PAN or empty string",
  "name": "person full name or empty string",
  "father_name": "father full name or empty string",
  "dob": "DD/MM/YYYY or empty string",
  "pan_holder_type": "Individual/Company/HUF/Firm/AOP/Trust/Unknown",
  "surname_initial": "5th char of PAN or empty string",
  "signature_present": false,
  "signature_location": "",
  "photo_present": false,
  "qr_code_present": false,
  "hologram_visible": false,
  "image_quality": "good/fair/poor",
  "card_orientation": "correct/rotated/unclear",
  "extraction_confidence": 0.85,
  "extraction_notes": "brief note on OCR corrections made"
}}

Return ONLY the JSON. No explanation text."""


# ── Card detection ────────────────────────────────────────────────────────────

def detect_and_crop_card(image_path: str) -> list[str]:
    """
    Detect PAN card(s) in a wide photo and crop each one.
    Returns a list of cropped image paths (or [image_path] if already card-sized).

    PAN card standard: ISO 7810 ID-1 — 85.6 × 53.98 mm — aspect ratio 1.586.
    """
    img = cv2.imread(image_path)
    if img is None:
        return [image_path]

    h, w = img.shape[:2]
    if 1.4 <= w / h <= 1.8:          # already card-proportioned
        return [image_path]

    gray    = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges   = cv2.Canny(blurred, 50, 150)
    dilated = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    base = os.path.splitext(image_path)[0]
    cropped_paths: list[str] = []

    for i, cnt in enumerate(contours):
        if cv2.contourArea(cnt) < w * h * 0.05:
            continue
        x, y, cw, ch = cv2.boundingRect(cnt)
        if ch == 0 or not (1.35 <= cw / ch <= 1.85):
            continue
        pad_x, pad_y = int(cw * 0.02), int(ch * 0.02)
        x1, y1 = max(0, x - pad_x),      max(0, y - pad_y)
        x2, y2 = min(w, x + cw + pad_x), min(h, y + ch + pad_y)
        crop_path = f"{base}_card_{i}.jpg"
        cv2.imwrite(crop_path, img[y1:y2, x1:x2])
        cropped_paths.append(crop_path)

    return cropped_paths if cropped_paths else [image_path]


def validate_pan_card_layout(image_path: str) -> dict:
    """
    Validate PAN card dimensions against ISO 7810 ID-1 standard.
    Standard aspect ratio: 1.586. Tolerance: ±10 %.
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"layout_valid": False, "flags": ["IMAGE_LOAD_FAILED"]}

    h, w  = img.shape[:2]
    aspect = w / h
    flags: list[str] = []

    if not (1.35 <= aspect <= 1.85):
        flags.append(f"WRONG_ASPECT_RATIO_{aspect:.2f}_expected_1.586")
    if w < 400 or h < 250:
        flags.append("LOW_RESOLUTION_TEXT_MAY_BE_UNREADABLE")
    if w < h:
        flags.append("CARD_IS_PORTRAIT_SHOULD_BE_LANDSCAPE")

    return {
        "layout_valid":       len(flags) == 0,
        "aspect_ratio":       round(aspect, 3),
        "resolution":         f"{w}x{h}",
        "standard_ratio":     1.586,
        "deviation_percent":  round(abs(aspect - 1.586) / 1.586 * 100, 1),
        "flags":              flags,
    }


# ── Groq Llama 3.3 extraction ─────────────────────────────────────────────────

def extract_pan_fields_with_claude(image_path: str,
                                    ocr_text: str | None = None,
                                    ocr_confidence: float = 0.0) -> dict:
    """
    Use Groq (Llama-3.3-70B) to extract all PAN card fields from an image.
    Pipeline: OCR text (pre-computed or freshly run) → Llama 3.3 → structured JSON.

    Args:
        image_path:     Path to the card image.
        ocr_text:       Pre-computed OCR text.  Pass this to avoid a redundant
                        OCR run — the caller (main.py) already ran OCR for
                        classification.  If None, OCR is run internally.
        ocr_confidence: Confidence of the pre-computed OCR result (0–1).
    """
    try:
        # Step 1: OCR — reuse caller's result when available to avoid double run
        if not ocr_text:
            from app.ocr import run_ocr  # lazy import — avoids circular dependency
            ext = os.path.splitext(image_path)[1].lower()
            file_type = "pdf" if ext == ".pdf" else "image"
            ocr_result = run_ocr(image_path, file_type)
            ocr_text       = ocr_result.get("text", "").strip()
            ocr_confidence = float(ocr_result.get("confidence") or 0.0)

        ocr_text = (ocr_text or "").strip()
        if not ocr_text:
            return _vision_error("OCR returned empty text — cannot extract fields")

        # Step 2: Send OCR text to Llama 3.3 for structured field extraction
        client = Groq(api_key=os.environ["GROQ_API_KEY"])

        response = client.chat.completions.create(
            model=_LLM_MODEL,
            messages=[{
                "role": "user",
                "content": _EXTRACTION_PROMPT.format(ocr_text=ocr_text),
            }],
            max_tokens=1024,
            temperature=0.0,
        )

        raw = response.choices[0].message.content.strip()

        # Strip markdown code fences if present
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()

        extracted = json.loads(raw)
        extracted["engine"] = "groq_llama3.3"
        extracted["error"]  = None
        return extracted

    except json.JSONDecodeError as e:
        return _vision_error(f"JSON parse error: {e}")
    except Exception as e:
        return _vision_error(str(e))


def _vision_error(msg: str) -> dict:
    return {
        "pan_number": "", "name": "", "father_name": "", "dob": "",
        "pan_holder_type": "Unknown", "surname_initial": "",
        "signature_present": False, "signature_location": "",
        "photo_present": False, "qr_code_present": False,
        "hologram_visible": False, "image_quality": "poor",
        "card_orientation": "unclear", "extraction_confidence": 0.0,
        "extraction_notes": msg,
        "engine": "groq_llama3.3", "error": msg,
    }


# ── PAN structure validation ──────────────────────────────────────────────────

def validate_pan_number_structure(pan: str) -> dict:
    """
    Validate PAN number against Income Tax Department format: AAAAA9999A.
    Position 4 = holder type. Position 5 = surname initial.
    """
    if not pan:
        return {"valid": False, "reason": "PAN number is empty", "pan": ""}

    pan = pan.upper().strip()

    if not re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', pan):
        return {
            "valid": False,
            "reason": f"Invalid format. Expected AAAAA9999A, got {pan}",
            "pan": pan,
        }

    holder_char = pan[3]
    if holder_char not in _HOLDER_TYPES:
        return {
            "valid": False,
            "reason": f"Invalid holder type '{holder_char}' at position 4. "
                      f"Valid: {', '.join(_HOLDER_TYPES)}",
            "pan": pan,
        }

    return {
        "valid": True,
        "pan":   pan,
        "structure": {
            "random_prefix":      pan[:3],
            "holder_type_char":   holder_char,
            "holder_type":        _HOLDER_TYPES[holder_char],
            "surname_initial":    pan[4],
            "sequential_number":  pan[5:9],
            "check_digit":        pan[9],
        },
        "is_individual": holder_char == "P",
        "reason": f"Valid PAN for {_HOLDER_TYPES[holder_char]}",
    }


# ── Signature requirement check ───────────────────────────────────────────────

def check_signature_requirement(extracted: dict) -> dict:
    """Return guidance if PAN card appears unsigned."""
    if extracted.get("signature_present"):
        return {
            "signature_valid":  True,
            "message":          "Signature detected on card",
            "action_required":  None,
            "guidance":         None,
        }
    return {
        "signature_valid":  False,
        "message":          "No signature detected on PAN card",
        "action_required":  "SIGN_REQUIRED",
        "guidance": (
            "The white rectangular strip on the right side of the card "
            "requires the cardholder's signature to be legally valid. "
            "Please sign in the white box on the front of your PAN card."
        ),
        "location": "White rectangular strip on right-centre of card front face",
    }


# ── CLI test ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    test_image = (
        sys.argv[1] if len(sys.argv) > 1
        else "./data/samples/Pan_Card/AALAE0983J.jpg"
    )

    print("=== CARD DETECTION ===")
    cards = detect_and_crop_card(test_image)
    print(f"Found {len(cards)} card(s): {cards}")

    print("\n=== LAYOUT VALIDATION ===")
    layout = validate_pan_card_layout(test_image)
    print(json.dumps(layout, indent=2))

    print("\n=== GROQ LLAMA 3.3 EXTRACTION ===")
    result = extract_pan_fields_with_claude(test_image)
    print(json.dumps(result, indent=2))

    if result.get("pan_number"):
        print("\n=== PAN STRUCTURE VALIDATION ===")
        print(json.dumps(validate_pan_number_structure(result["pan_number"]), indent=2))

    print("\n=== SIGNATURE CHECK ===")
    print(json.dumps(check_signature_requirement(result), indent=2))
