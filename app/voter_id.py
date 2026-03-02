"""
app/voter_id.py
Voter ID / EPIC (Election Photo Identity Card) validation.

EPIC Number format: 3 uppercase letters (state/district code) + 7 digits.
Pattern: [A-Z]{3}[0-9]{7}
"""
import re
import cv2
import numpy as np

# State prefix codes issued by Election Commission of India
_EPIC_STATE_PREFIXES = {
    "AAA": "Andhra Pradesh", "SPA": "Andhra Pradesh", "APC": "Andhra Pradesh",
    "UBA": "Uttar Pradesh",  "UTA": "Uttar Pradesh",  "UTB": "Uttar Pradesh",
    "TNA": "Tamil Nadu",     "TNB": "Tamil Nadu",      "TNC": "Tamil Nadu",
    "MHA": "Maharashtra",    "MHB": "Maharashtra",
    "KAA": "Karnataka",      "KAB": "Karnataka",
    "KLA": "Kerala",         "KLB": "Kerala",
    "GJA": "Gujarat",        "GJB": "Gujarat",
    "DLA": "Delhi",          "DLB": "Delhi",
    "WBA": "West Bengal",    "WBB": "West Bengal",
    "RJA": "Rajasthan",      "RJB": "Rajasthan",
    "BRA": "Bihar",          "BRB": "Bihar",
    "MPA": "Madhya Pradesh", "MPB": "Madhya Pradesh",
    "ODA": "Odisha",         "ODB": "Odisha",
    "PBA": "Punjab",         "HRA": "Haryana",
    "ASA": "Assam",          "JHA": "Jharkhand",
    "CGA": "Chhattisgarh",   "UKA": "Uttarakhand",
    "HPA": "Himachal Pradesh","GOA": "Goa",
    "TGA": "Telangana",      "TGB": "Telangana",
}

_EPIC_PATTERN = re.compile(r'\b([A-Z]{3})([0-9]{7})\b')


def validate_epic_number(epic: str) -> dict:
    """
    Validate EPIC number format and decode state prefix.
    Format: AAA9999999 (3 letters + 7 digits, total 10 chars).
    """
    clean = re.sub(r'[\s\-]', '', (epic or "").upper().strip())

    if not clean:
        return {"valid": False, "reason": "EPIC number is empty", "epic": ""}

    m = re.fullmatch(r'([A-Z]{3})([0-9]{7})', clean)
    if not m:
        return {
            "valid": False,
            "reason": f"Format invalid — expected AAA9999999, got '{clean}'",
            "epic": clean,
        }

    prefix, serial = m.group(1), m.group(2)

    # Look up state from prefix (try full 3-char, then first 2 chars)
    state = (_EPIC_STATE_PREFIXES.get(prefix)
             or next((v for k, v in _EPIC_STATE_PREFIXES.items() if k[:2] == prefix[:2]), "Unknown State"))

    return {
        "valid":         True,
        "epic":          clean,
        "prefix_code":   prefix,
        "serial_number": serial,
        "issuing_state": state,
        "format":        "ECI EPIC AAA9999999",
        "reason":        f"Valid EPIC — issued in {state}",
    }


def extract_epic_from_text(ocr_text: str) -> str:
    """Extract EPIC number from raw OCR text."""
    m = _EPIC_PATTERN.search(ocr_text.upper())
    return (m.group(1) + m.group(2)) if m else ""


def detect_eci_hologram(image_path: str) -> dict:
    """
    Detect the ECI holographic seal on modern Voter IDs.

    Method: Specular-reflection analysis.
    Genuine holograms produce intense, narrow bright spots
    (glint highlights) that shift position with viewing angle.
    We simulate this by looking for isolated high-intensity
    clusters in the expected seal zone (top-right quadrant).
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"hologram_detected": False, "score": 0.0, "error": "image_load_failed"}

    h, w = img.shape[:2]
    # ECI seal expected in top-right area of the card
    roi = img[0:int(h * 0.45), int(w * 0.55):w]

    gray   = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    # Bright glint cluster detection
    _, bright_mask = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY)

    contours, _ = cv2.findContours(bright_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    isolated_glints = [c for c in contours if 4 < cv2.contourArea(c) < 300]

    # Specular reflection map: high local variance in L channel
    lab    = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB)
    l_chan = lab[:, :, 0].astype(float)
    local_var = float(cv2.Laplacian(l_chan, cv2.CV_64F).var())

    glint_density = len(isolated_glints) / max(roi.shape[0] * roi.shape[1] / 1000, 1)
    hologram_score = min(1.0, (glint_density / 5.0) * 0.6 + min(local_var / 2000, 1.0) * 0.4)

    # Color check: genuine ECI holograms show gold/silver iridescence
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    gold_mask   = cv2.inRange(hsv, (15, 50, 150), (35, 255, 255))
    silver_mask = cv2.inRange(hsv, (0, 0, 180), (180, 30, 255))
    iridescent  = bool(np.sum(gold_mask) + np.sum(silver_mask) > 500)

    return {
        "hologram_detected": hologram_score > 0.25 or iridescent,
        "score":             round(hologram_score, 3),
        "glint_count":       len(isolated_glints),
        "glint_density":     round(glint_density, 3),
        "iridescent_colors": iridescent,
        "local_variance":    round(local_var, 1),
        "verdict":           (
            "ECI hologram consistent with genuine card"
            if hologram_score > 0.25 or iridescent
            else "No hologram detected — possible fake or photocopy"
        ),
    }


def detect_voter_id_layout(image_path: str) -> dict:
    """
    Validate modern e-EPIC PVC card layout.
    Expected: landscape orientation, ECI blue color scheme.
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"layout_valid": False, "flags": ["IMAGE_LOAD_FAILED"]}

    h, w = img.shape[:2]
    aspect = w / h
    flags: list[str] = []

    if not (1.3 <= aspect <= 1.9):
        flags.append(f"WRONG_ASPECT_RATIO_{aspect:.2f}")
    if w < 350:
        flags.append("LOW_RESOLUTION")

    # ECI color: orange-white-blue tricolor band at top
    hsv = cv2.cvtColor(img[0:int(h * 0.15), :], cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(hsv, (8, 100, 100), (25, 255, 255))
    blue   = cv2.inRange(hsv, (100, 60, 60), (140, 255, 255))
    has_tricolor = bool(np.sum(orange) > 300 and np.sum(blue) > 300)

    return {
        "layout_valid":    len(flags) == 0,
        "aspect_ratio":    round(aspect, 3),
        "resolution":      f"{w}x{h}",
        "has_eci_tricolor": has_tricolor,
        "flags":           flags,
    }


def validate_voter_id(ocr_text: str, image_path: str) -> dict:
    """Full Voter ID validation entry point."""
    try:
        epic_raw       = extract_epic_from_text(ocr_text)
        epic_result    = validate_epic_number(epic_raw)
        hologram       = detect_eci_hologram(image_path)
        layout         = detect_voter_id_layout(image_path)

        # Extract other fields from OCR text
        name_match = re.search(r'(?:name|naam)[:\s]+([A-Z\s]{4,40})', ocr_text, re.IGNORECASE)
        dob_match  = re.search(r'\b(\d{2}[/\-]\d{2}[/\-]\d{4})\b', ocr_text)

        extracted = {
            "epic_number": {"value": epic_raw,                                    "confidence": 0.95 if epic_raw else 0.0},
            "name":        {"value": name_match.group(1).strip() if name_match else "", "confidence": 0.8},
            "dob":         {"value": dob_match.group(1) if dob_match else "",     "confidence": 0.85},
            "issuing_state":{"value": epic_result.get("issuing_state", ""),       "confidence": 0.9},
        }

        return {
            "template_id":     "central::voter_id_v1",
            "overall_valid":   epic_result.get("valid", False),
            "extracted_fields": extracted,
            "epic_validation": epic_result,
            "security_checks": {
                "epic_format_valid":    epic_result.get("valid", False),
                "hologram_detected":    hologram.get("hologram_detected", False),
                "layout_valid":         layout.get("layout_valid", False),
                "has_eci_tricolor":     layout.get("has_eci_tricolor", False),
                "hologram_score":       hologram.get("score", 0.0),
            },
            "hologram":    hologram,
            "layout":      layout,
            "error":       None,
        }
    except Exception as e:
        return {"template_id": "central::voter_id_v1", "overall_valid": False, "error": str(e)}


if __name__ == "__main__":
    import json
    sample = "EPIC: SPA1234567 Name: RAJESH KUMAR DOB: 01/01/1985"
    print(json.dumps(validate_voter_id(sample, "./data/samples/voter_id.jpg"), indent=2))
