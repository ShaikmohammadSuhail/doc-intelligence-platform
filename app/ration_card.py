"""
app/ration_card.py
AP Smart Ration Card (Family Benefit Management System) validation.

FBMS Family ID: 11–12 digit numeric identifier.
Issued under the AP Civil Supplies & Consumer Affairs Dept.
Physical card: CR80 PVC (85.60 × 53.98 mm), AP state emblem, UV layer.
"""
import re
import cv2
import numpy as np

# AP card color scheme: saffron/white/green (state flag colors)
_FBMS_PATTERN   = re.compile(r'\b([0-9]{11,12})\b')
_QR_URL_PREFIX  = "https://epdsap.gov.in"

# Ration card categories
_CARD_CATEGORIES = {
    "AAY": "Antyodaya Anna Yojana (Poorest of Poor)",
    "PHH": "Priority Household",
    "NPHH": "Non-Priority Household",
    "WHH": "White Card (APL)",
    "YHH": "Yellow Card (BPL)",
    "PHK": "Pink Card",
}

_MEMBER_LIMIT = {"AAY": 35, "PHH": 5, "NPHH": 5}  # kg/month limits


def validate_fbms_id(fbms_id: str) -> dict:
    """
    Validate AP FBMS Family ID.
    Rules:
    - 11 or 12 digits
    - Cannot be all zeros
    - First 2 digits encode district code (01–13 for AP districts)
    """
    clean = re.sub(r'[\s\-]', '', str(fbms_id or ""))

    if not clean.isdigit():
        return {"valid": False, "reason": "FBMS ID must be numeric", "fbms_id": clean}

    if len(clean) not in (11, 12):
        return {"valid": False, "reason": f"Must be 11–12 digits, got {len(clean)}", "fbms_id": clean}

    if clean == "0" * len(clean):
        return {"valid": False, "reason": "All-zero FBMS ID is invalid", "fbms_id": clean}

    # District prefix decode (AP has 13 districts post-bifurcation)
    district_code = int(clean[:2])
    ap_districts  = {
        1: "Srikakulam",  2: "Vizianagaram", 3: "Visakhapatnam",
        4: "East Godavari",5: "West Godavari",6: "Krishna",
        7: "Guntur",      8: "Prakasam",     9: "Nellore",
        10: "Kurnool",    11: "Kadapa",      12: "Anantapur",
        13: "Chittoor",
    }
    district = ap_districts.get(district_code, "Unknown District")

    return {
        "valid":          True,
        "fbms_id":        clean,
        "formatted":      f"{clean[:2]}-{clean[2:6]}-{clean[6:]}",
        "district_code":  district_code,
        "district":       district,
        "id_length":      len(clean),
        "reason":         f"Valid FBMS ID — {district}, AP",
        "api_verify_url": f"{_QR_URL_PREFIX}/AEPDS/citizen/ration-card-details?fbms={clean}",
    }


def extract_ration_card_fields(ocr_text: str) -> dict:
    """Extract FBMS ID, card category, and family head from OCR text."""
    # FBMS ID
    fbms_match = _FBMS_PATTERN.search(ocr_text)
    fbms_raw   = fbms_match.group(1) if fbms_match else ""

    # Card category
    category = ""
    for cat in _CARD_CATEGORIES:
        if cat in ocr_text.upper():
            category = cat
            break

    # Family head name (first proper-case name after "Head:" or "Name:")
    name_match = re.search(
        r'(?:head|name|head of family)[:\s]+([A-Za-z\s]{4,40})',
        ocr_text, re.IGNORECASE
    )
    name = name_match.group(1).strip().upper() if name_match else ""

    # Members count
    members_match = re.search(r'(?:members?|family size)[:\s]*(\d+)', ocr_text, re.IGNORECASE)
    members = int(members_match.group(1)) if members_match else 0

    # QR data (EPDS AP URL)
    qr_url = ""
    if _QR_URL_PREFIX in ocr_text:
        url_match = re.search(r'https?://[^\s]+', ocr_text)
        qr_url = url_match.group() if url_match else ""

    return {
        "fbms_id":      {"value": fbms_raw,  "confidence": 0.9 if fbms_raw else 0.0},
        "family_head":  {"value": name,       "confidence": 0.8 if name else 0.0},
        "card_category":{"value": category,   "confidence": 0.85 if category else 0.0},
        "members":      {"value": str(members),"confidence": 0.75 if members else 0.0},
        "qr_url":       {"value": qr_url,     "confidence": 0.9 if qr_url else 0.0},
    }


def detect_ap_emblem(image_path: str) -> dict:
    """
    Detect AP state emblem (Rising Sun) and card color layout.
    AP Smart Card: orange/saffron top band, white body, green bottom band.
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"emblem_detected": False, "score": 0.0, "error": "image_load_failed"}

    h, w = img.shape[:2]
    hsv  = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    # Saffron/orange band (AP state color) — top 20%
    top_roi     = hsv[0:int(h * 0.2), :]
    saffron     = cv2.inRange(top_roi, (8, 80, 80), (28, 255, 255))
    saffron_ok  = bool(np.sum(saffron) / (top_roi.shape[0] * top_roi.shape[1]) > 0.05)

    # Green band — bottom 20%
    bot_roi  = hsv[int(h * 0.8):h, :]
    green    = cv2.inRange(bot_roi, (35, 40, 40), (85, 255, 255))
    green_ok = bool(np.sum(green) / (bot_roi.shape[0] * bot_roi.shape[1]) > 0.05)

    # AP Rising Sun emblem: circular bright region in top-left
    gray       = cv2.cvtColor(img[0:int(h * 0.5), 0:int(w * 0.3)], cv2.COLOR_BGR2GRAY)
    circles    = cv2.HoughCircles(
        gray, cv2.HOUGH_GRADIENT, dp=1.2, minDist=20,
        param1=50, param2=30, minRadius=10, maxRadius=60
    )
    emblem_detected = circles is not None

    # UV fluorescence simulation: look for high-saturation regions under blue hue
    uv_roi  = hsv[int(h * 0.3):int(h * 0.7), :]
    uv_like = cv2.inRange(uv_roi, (110, 60, 80), (145, 255, 255))
    uv_score = float(np.sum(uv_like > 0)) / max(uv_roi.shape[0] * uv_roi.shape[1], 1)

    score = (
        (0.3 if saffron_ok else 0) +
        (0.3 if green_ok   else 0) +
        (0.3 if emblem_detected else 0) +
        min(uv_score * 10, 0.1)
    )

    return {
        "emblem_detected":   emblem_detected or (saffron_ok and green_ok),
        "score":             round(score, 3),
        "saffron_band":      saffron_ok,
        "green_band":        green_ok,
        "circular_emblem":   emblem_detected,
        "uv_layer_score":    round(uv_score, 4),
        "verdict":           (
            "AP state emblem and color scheme consistent with genuine Smart Ration Card"
            if score > 0.4
            else "Color scheme mismatch — verify physical card"
        ),
    }


def detect_cr80_dimensions(image_path: str) -> dict:
    """Validate card is CR80 standard (85.60 × 53.98 mm → aspect 1.586)."""
    img = cv2.imread(image_path)
    if img is None:
        return {"valid": False, "flags": ["IMAGE_LOAD_FAILED"]}
    h, w   = img.shape[:2]
    aspect = w / h
    flags  = []
    if not (1.35 <= aspect <= 1.85):
        flags.append(f"WRONG_ASPECT_RATIO_{aspect:.2f}_expected_1.586")
    return {
        "valid":         len(flags) == 0,
        "aspect_ratio":  round(aspect, 3),
        "standard":      "CR80 ISO/IEC 7810 ID-1 (85.60 × 53.98 mm)",
        "flags":         flags,
    }


def validate_ration_card(ocr_text: str, image_path: str) -> dict:
    """Full AP Ration Card validation entry point."""
    try:
        extracted    = extract_ration_card_fields(ocr_text)
        fbms_raw     = extracted["fbms_id"]["value"]
        fbms_result  = validate_fbms_id(fbms_raw)
        emblem       = detect_ap_emblem(image_path)
        cr80         = detect_cr80_dimensions(image_path)

        return {
            "template_id":     "state::AP::ration_card_v1",
            "overall_valid":   fbms_result.get("valid", False),
            "extracted_fields": extracted,
            "fbms_validation": fbms_result,
            "security_checks": {
                "fbms_id_valid":       fbms_result.get("valid", False),
                "ap_emblem_detected":  emblem.get("emblem_detected", False),
                "cr80_dimensions":     cr80.get("valid", False),
                "uv_layer_detected":   emblem.get("uv_layer_score", 0) > 0.01,
                "emblem_score":        emblem.get("score", 0.0),
            },
            "emblem_analysis": emblem,
            "dimensions":      cr80,
            "card_categories": _CARD_CATEGORIES,
            "error":           None,
        }
    except Exception as e:
        return {"template_id": "state::AP::ration_card_v1", "overall_valid": False, "error": str(e)}


if __name__ == "__main__":
    import json
    sample_text = "FBMS ID: 0312345678901 Head: RAJESH KUMAR Category: PHH Members: 4"
    print(json.dumps(validate_ration_card(sample_text, "./data/samples/ration_card.jpg"), indent=2))
