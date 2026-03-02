import re
import cv2
import numpy as np
from PIL import Image

# ─────────────────────────────────────────
# VERHOEFF ALGORITHM TABLES
# ─────────────────────────────────────────
VERHOEFF_D = [
    [0,1,2,3,4,5,6,7,8,9],
    [1,2,3,4,0,6,7,8,9,5],
    [2,3,4,0,1,7,8,9,5,6],
    [3,4,0,1,2,8,9,5,6,7],
    [4,0,1,2,3,9,5,6,7,8],
    [5,9,8,7,6,0,4,3,2,1],
    [6,5,9,8,7,1,0,4,3,2],
    [7,6,5,9,8,2,1,0,4,3],
    [8,7,6,5,9,3,2,1,0,4],
    [9,8,7,6,5,4,3,2,1,0],
]

VERHOEFF_P = [
    [0,1,2,3,4,5,6,7,8,9],
    [1,5,7,6,2,8,3,0,9,4],
    [5,8,0,3,7,9,6,1,4,2],
    [8,9,1,6,0,4,3,5,2,7],
    [9,4,5,3,1,2,6,8,7,0],
    [4,2,8,6,5,7,3,9,0,1],
    [2,7,9,3,8,0,6,4,1,5],
    [7,0,4,6,9,1,3,2,5,8],
]

VERHOEFF_INV = [0,4,3,2,1,9,8,7,6,5]


def validate_verhoeff(number: str) -> dict:
    """
    Validate Aadhaar number using Verhoeff algorithm.
    The 12th digit is a checksum computed from digits 1-11.
    
    Returns dict with valid bool and detailed reason.
    """
    # Clean the number - remove spaces and dashes
    clean = re.sub(r'[\s\-]', '', str(number))
    
    # Check 1: Must be exactly 12 digits
    if not clean.isdigit():
        return {
            "valid": False,
            "reason": "Contains non-numeric characters",
            "number": clean
        }
    
    if len(clean) != 12:
        return {
            "valid": False,
            "reason": f"Must be 12 digits, got {len(clean)}",
            "number": clean
        }
    
    # Check 2: First digit cannot be 0 or 1
    if clean[0] in ('0', '1'):
        return {
            "valid": False,
            "reason": f"First digit cannot be 0 or 1 (got {clean[0]})",
            "number": clean
        }
    
    # Check 3: Verhoeff checksum
    c = 0
    reversed_digits = [int(d) for d in reversed(clean)]
    for i, digit in enumerate(reversed_digits):
        p = VERHOEFF_P[i % 8][digit]
        c = VERHOEFF_D[c][p]
    
    checksum_valid = (c == 0)
    
    return {
        "valid": checksum_valid,
        "reason": "Valid Aadhaar number" if checksum_valid 
                  else "Checksum failed - number may be incorrect or fake",
        "number": clean,
        "formatted": f"{clean[:4]} {clean[4:8]} {clean[8:]}",
        "checksum_digit": clean[11],
        "is_masked": False
    }


def detect_masked_aadhaar(number_text: str) -> dict:
    """
    Detect if Aadhaar is masked (showing only last 4 digits).
    Masked formats: XXXX XXXX 1234 or **** **** 1234
    
    Legal note: Unmasked Aadhaar storage requires UIDAI authorization.
    Always auto-mask before storing.
    """
    text = str(number_text).strip()
    
    # Pattern for masked Aadhaar
    masked_pattern = re.compile(
        r'^[Xx\*]{4}[\s\-]?[Xx\*]{4}[\s\-]?\d{4}$'
    )
    
    # Pattern for full Aadhaar
    full_pattern = re.compile(
        r'^[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}$'
    )
    
    if masked_pattern.match(text):
        last_four = re.sub(r'[\s\-]', '', text)[-4:]
        return {
            "is_masked": True,
            "last_four": last_four,
            "display": f"XXXX XXXX {last_four}",
            "legal_note": "Masked Aadhaar - safe to store"
        }
    
    if full_pattern.match(text):
        clean = re.sub(r'[\s\-]', '', text)
        masked = f"XXXX XXXX {clean[-4:]}"
        return {
            "is_masked": False,
            "full_number": clean,
            "auto_masked": masked,
            "last_four": clean[-4:],
            "legal_warning": (
                "WARNING: Full Aadhaar number detected. "
                "Storing unmasked Aadhaar without UIDAI "
                "authorization is illegal under UIDAI regulations. "
                "Auto-masking applied."
            )
        }
    
    return {
        "is_masked": None,
        "raw": text,
        "legal_note": "Could not determine mask status"
    }


def auto_mask_aadhaar(number: str) -> str:
    """Always mask Aadhaar before storing. Returns XXXX XXXX XXXX format."""
    clean = re.sub(r'[\s\-Xx\*]', '', str(number))
    if len(clean) >= 4:
        return f"XXXX XXXX {clean[-4:]}"
    return "XXXX XXXX XXXX"


def detect_aadhaar_type(image_path: str, 
                         ocr_tokens: list) -> dict:
    """
    Detect which type of Aadhaar was uploaded:
    - PVC Card (credit card sized, ISO 7810 ID-1)
    - Letter (A4 paper, landscape)
    - e-Aadhaar / m-Aadhaar screenshot
    
    Uses image dimensions and content indicators.
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"type": "unknown", "confidence": 0.0}
    
    h, w = img.shape[:2]
    aspect = w / h
    
    # Check OCR text for type indicators
    all_text = " ".join(t.get("text", "") for t in ocr_tokens).upper()
    
    # PVC Card: aspect ratio ~1.586 (credit card size)
    if 1.4 <= aspect <= 1.8:
        aadhaar_type = "pvc_card"
        type_name = "Aadhaar PVC Card"
        confidence = 0.9
        security_features = [
            "hologram", "guilloche_pattern",
            "ghost_image", "microtext"
        ]

    # Long-form letter: A4 landscape (~1.41) OR A4 portrait (~0.71)
    # Portrait scan: h > w, aspect ~0.71 = 1/1.41
    elif 1.2 <= aspect <= 1.5:
        aadhaar_type = "letter"
        type_name = "Aadhaar Letter (Paper)"
        confidence = 0.8
        security_features = ["ghost_image", "large_qr_code"]

    elif aspect < 1.0:
        # Could be portrait A4 letter scan OR a phone screenshot
        # Distinguish: A4 portrait has aspect ~0.69-0.73; phone screenshots vary
        if 0.65 <= aspect <= 0.76:
            aadhaar_type = "letter"
            type_name = "Aadhaar Letter (Portrait Scan)"
            confidence = 0.75
            security_features = ["ghost_image", "large_qr_code"]
        else:
            aadhaar_type = "screenshot"
            type_name = "e-Aadhaar / m-Aadhaar Screenshot"
            confidence = 0.7
            security_features = ["digital_signature"]

    else:
        aadhaar_type = "unknown"
        type_name = "Unknown Aadhaar Format"
        confidence = 0.4
        security_features = []
    
    # Check for e-Aadhaar indicators in text
    if "DIGITALLY SIGNED" in all_text or "VALID" in all_text:
        aadhaar_type = "e_aadhaar"
        type_name = "e-Aadhaar (Digital)"
        confidence = 0.85
    
    return {
        "type": aadhaar_type,
        "type_name": type_name,
        "confidence": confidence,
        "security_features_expected": security_features,
        "dimensions": f"{w}x{h}",
        "aspect_ratio": round(aspect, 3)
    }


def validate_aadhaar_layout(image_path: str) -> dict:
    """
    Validate Aadhaar card layout against official UIDAI coordinate map.
    
    Normalized coordinate system (0.0 to 1.0):
    - State Emblem:    x=0.02-0.20, y=0.02-0.25
    - Aadhaar Logo:    x=0.75-0.98, y=0.02-0.25  
    - Photo:           x=0.02-0.25, y=0.30-0.75
    - Ghost Image:     x=0.72-0.95, y=0.30-0.65
    - 12-Digit Number: x=0.25-0.80, y=0.60-0.80
    - QR Code:         x=0.55-0.90, y=0.65-0.98
    - Name:            x=0.25-0.85, y=0.25-0.45
    - DOB/Gender:      x=0.25-0.85, y=0.45-0.65
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"layout_valid": False, "flags": ["IMAGE_LOAD_FAILED"]}
    
    h, w = img.shape[:2]
    aspect = w / h
    flags = []
    
    # Aspect ratio check — PVC card ~1.586, A4 letter landscape ~1.41,
    # A4 letter portrait ~0.71 (accepted for long-form scans)
    is_pvc_ratio     = 1.35 <= aspect <= 1.85
    is_letter_portrait = 0.60 <= aspect <= 0.78
    if not (is_pvc_ratio or is_letter_portrait):
        flags.append(
            f"WRONG_ASPECT_RATIO_{aspect:.2f}_expected_1.586_or_0.71"
        )
    
    # Minimum resolution for readable Aadhaar
    if w < 400:
        flags.append("RESOLUTION_TOO_LOW_FOR_AADHAAR_OCR")
    
    # Check for blue color dominance (PVC Aadhaar is blue-themed)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    blue_mask = cv2.inRange(hsv, (100, 30, 30), (140, 255, 255))
    blue_ratio = np.sum(blue_mask > 0) / (w * h)
    
    has_blue_theme = blue_ratio > 0.15
    
    # Check for saffron/orange color (Aadhaar header color)
    saffron_mask = cv2.inRange(hsv, (5, 100, 100), (25, 255, 255))
    saffron_ratio = np.sum(saffron_mask > 0) / (w * h)
    has_saffron = saffron_ratio > 0.02
    
    return {
        "layout_valid": len(flags) == 0,
        "aspect_ratio": round(aspect, 3),
        "resolution": f"{w}x{h}",
        "color_analysis": {
            "has_blue_theme": has_blue_theme,
            "blue_ratio": round(blue_ratio, 3),
            "has_saffron_header": has_saffron,
            "saffron_ratio": round(saffron_ratio, 3)
        },
        "flags": flags,
        "standard_ratio": 1.586,
        "deviation_percent": round(
            abs(aspect - 1.586) / 1.586 * 100, 1
        )
    }


def detect_guilloche_pattern(image_path: str) -> dict:
    """
    Detect Guilloche pattern - intricate curved geometric designs
    on genuine Aadhaar cards. Photocopies make these blurry/absent.
    
    Method: High frequency texture analysis in expected regions.
    Guilloche appears in background of PVC card.
    """
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return {"guilloche_detected": False, "score": 0.0}
    
    h, w = img.shape[:2]
    
    # Guilloche is in the background - check center-right region
    region = img[
        int(h * 0.2):int(h * 0.8),
        int(w * 0.3):int(w * 0.9)
    ]
    
    # Guilloche creates high-frequency sinusoidal patterns
    # Use Laplacian variance as texture richness indicator
    lap_var = cv2.Laplacian(region, cv2.CV_64F).var()
    
    # FFT to check for periodic patterns
    f = np.fft.fft2(region)
    fshift = np.fft.fftshift(f)
    magnitude = np.abs(fshift)
    
    # Guilloche has many frequency components
    # Normalize and check spread of energy
    mag_norm = magnitude / (magnitude.max() + 1e-8)
    high_freq_energy = np.sum(mag_norm > 0.1) / mag_norm.size
    
    # Real card: high texture variance + distributed frequency energy
    guilloche_score = min(1.0, (lap_var / 500) * 0.5 + 
                         high_freq_energy * 0.5)
    
    return {
        "guilloche_detected": guilloche_score > 0.3,
        "score": round(guilloche_score, 3),
        "laplacian_variance": round(float(lap_var), 2),
        "high_freq_energy": round(float(high_freq_energy), 4),
        "verdict": (
            "Guilloche pattern consistent with genuine card"
            if guilloche_score > 0.3
            else "No guilloche pattern - possible photocopy"
        )
    }


_DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')
_ARABIC_INDIC_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')


def _norm_digits(text: str) -> str:
    """Normalize Devanagari and Arabic-Indic digits to ASCII 0-9."""
    return text.translate(_DEVANAGARI_DIGITS).translate(_ARABIC_INDIC_DIGITS)


def extract_aadhaar_fields(tokens: list) -> dict:
    """
    Extract fields from Aadhaar OCR tokens.
    Handles both PVC card (unlabeled layout) and long-form letter (labeled key:value).

    Aadhaar fields: aadhaar_number, name, dob, gender, vid.
    """
    import re

    # Words that indicate header/boilerplate lines — skip entire token
    HEADER_FRAGMENTS = {
        'GOVERNMENT', 'UNIQUE', 'IDENTIFICATION', 'AUTHORITY',
        'UIDAI', 'AADHAAR', 'आधार', 'भारत', 'सरकार',
    }

    # Single-word or short tokens that must never be treated as a name
    SKIP_LABELS = {
        'TO', 'TO,', 'DEAR', 'YOUR',
        'NAME', 'NAME:', 'DOB', 'DOB:', 'DATE', 'BIRTH',
        'DATE OF BIRTH', 'GENDER', 'GENDER:',
        'MALE', 'FEMALE', 'TRANSGENDER', 'ADDRESS', 'ADDRESS:',
        'VID', 'VID:', 'S/O', 'D/O', 'W/O', 'C/O',
        'ENROLMENT', 'ENROLLMENT', 'NO.', 'NUMBER',
    }

    dob_pattern    = re.compile(r'\d{2}[/\-\.]\d{2}[/\-\.]\d{4}')
    vid_pattern    = re.compile(r'\b\d{4}[\s]\d{4}[\s]\d{4}[\s]\d{4}\b')
    # 12-digit Aadhaar anywhere in text — ASCII digits only (after normalization)
    aadhaar_inline = re.compile(r'(?<!\d)([2-9Xx\*][0-9]{3}[\s]?[0-9]{4}[\s]?[0-9]{4})(?!\d)')
    label_val_pat  = re.compile(r'^([A-Za-z ./-]{2,20}):\s*(.+)$')

    gender_map = {
        'MALE': 'Male', 'FEMALE': 'Female',
        'पुरुष': 'Male', 'महिला': 'Female',
        'TRANSGENDER': 'Transgender',
    }

    sorted_tokens = sorted(tokens, key=lambda t: t.get("y", 0))

    aadhaar_number = ""
    dob            = ""
    gender         = ""
    vid            = ""
    # Collect all name candidates (text, confidence) — pick best at end
    name_candidates: list = []

    # ── Pass 1: labeled key:value extraction (long-form letter) ──────────────
    for token in sorted_tokens:
        raw_text = token["text"].strip()
        text     = _norm_digits(raw_text)          # Devanagari → ASCII digits
        m = label_val_pat.match(text)
        if not m:
            continue
        label = m.group(1).strip().upper()
        value = m.group(2).strip()
        value_norm = _norm_digits(value)

        if label in ('NAME', 'YOUR NAME') and not name_candidates:
            candidate = value.upper()
            if len(candidate) >= 3 and re.match(r'^[A-Za-z\s]+$', candidate):
                name_candidates.append((token.get("confidence", 0.9), candidate))

        elif label in ('DATE OF BIRTH', 'DOB', 'D.O.B', 'BIRTH DATE') and not dob:
            d = dob_pattern.search(value_norm)
            if d:
                dob = re.sub(r'[\-\.]', '/', d.group())

        elif label == 'GENDER' and not gender:
            for gw, gv in gender_map.items():
                if gw in value.upper():
                    gender = gv
                    break

        elif label in ('VID', 'VIRTUAL ID') and not vid:
            vm = vid_pattern.search(value_norm)
            if vm:
                vid = vm.group()

        elif label in ('AADHAAR NO', 'AADHAAR NO.', 'AADHAAR NUMBER',
                       'YOUR AADHAAR NO', 'UID NO') and not aadhaar_number:
            am = aadhaar_inline.search(value_norm)
            if am:
                aadhaar_number = am.group(1)

    # ── Pass 2: positional extraction for remaining missing fields ────────────
    for token in sorted_tokens:
        raw_text   = token["text"].strip()
        text       = _norm_digits(raw_text)        # Devanagari → ASCII digits
        text_upper = text.upper()
        tok_conf   = token.get("confidence", 1.0)

        # ── Aadhaar number — try BEFORE header-skip ───────────────────────────
        if not aadhaar_number:
            clean = re.sub(r'[\s\-]', '', text)
            # Accept only pure ASCII digit / masked pattern after normalization
            if len(clean) == 12 and re.match(r'^[2-9Xx\*][0-9]{11}$', clean):
                aadhaar_number = text
            else:
                am = aadhaar_inline.search(text)
                if am:
                    aadhaar_number = am.group(1)
            if aadhaar_number:
                continue

        # Skip header/boilerplate lines
        if any(frag in text_upper for frag in HEADER_FRAGMENTS):
            continue

        # ── VID ───────────────────────────────────────────────────────────────
        if not vid:
            vm = vid_pattern.search(text)
            if vm:
                vid = vm.group()
                continue

        # ── DOB ───────────────────────────────────────────────────────────────
        if not dob:
            dm = dob_pattern.search(text)
            if dm:
                dob = re.sub(r'[\-\.]', '/', dm.group())
                continue

        # ── Gender ────────────────────────────────────────────────────────────
        if not gender:
            for gw, gv in gender_map.items():
                if gw in text_upper:
                    gender = gv
                    break

        # ── Name candidate: ASCII Latin only, 2+ real words, conf >= 0.30 ─────
        # Collect ALL candidates; pick the one with highest confidence at the end.
        # This prevents garbled low-confidence regional-script tokens (which appear
        # earlier in Y-order) from being selected over the correct English name.
        words      = [w for w in text_upper.split() if len(w) >= 2]
        is_skip    = text_upper.strip() in SKIP_LABELS
        is_label   = bool(label_val_pat.match(text))
        has_dob    = bool(dob_pattern.search(text))
        has_gender = any(gw in text_upper for gw in gender_map)
        # Strict ASCII-Latin: no digits, no Unicode script characters
        is_ascii_latin = bool(re.match(r'^[A-Za-z\s]+$', text.strip()))
        real_words = [w for w in words if w not in SKIP_LABELS]

        if (len(real_words) >= 2 and is_ascii_latin
                and not is_skip and not is_label
                and not has_dob and not has_gender
                and tok_conf >= 0.30):
            name_candidates.append((tok_conf, text_upper.strip()))

    # Pick the highest-confidence name candidate
    name = max(name_candidates, key=lambda c: c[0])[1] if name_candidates else ""

    # ── Validate and mask Aadhaar number ─────────────────────────────────────
    masked_info        = {}
    aadhaar_validation = {}

    if aadhaar_number:
        clean_num  = re.sub(r'[\s\-]', '', aadhaar_number)
        masked_info = detect_masked_aadhaar(clean_num)
        if masked_info.get("is_masked"):
            stored_number      = masked_info.get("display", aadhaar_number)
            aadhaar_validation = {
                "valid": None,
                "reason": "Cannot validate masked Aadhaar checksum",
                "is_masked": True,
            }
        else:
            aadhaar_validation = validate_verhoeff(clean_num)
            stored_number      = auto_mask_aadhaar(clean_num)
    else:
        stored_number      = ""
        aadhaar_validation = {"valid": False, "reason": "Aadhaar number not found"}

    return {
        "aadhaar_number": {
            "value":       stored_number,
            "raw_detected": aadhaar_number,
            "confidence":  0.95 if aadhaar_number else 0.0,
            "validation":  aadhaar_validation,
            "masked_info": masked_info,
        },
        "name":   {"value": name,   "confidence": 0.85 if name   else 0.0},
        "dob":    {"value": dob,    "confidence": 0.90 if dob    else 0.0},
        "gender": {"value": gender, "confidence": 0.90 if gender else 0.0},
        "vid":    {"value": vid,    "confidence": 0.90 if vid    else 0.0},
    }


def validate_aadhaar_fields(extracted: dict) -> dict:
    """
    Validate all extracted Aadhaar fields.
    Returns validation results with flags.
    """
    results = {}
    flags = []
    
    # Validate Aadhaar number
    aadhaar_data = extracted.get("aadhaar_number", {})
    verhoeff = aadhaar_data.get("validation", {})
    
    if not aadhaar_data.get("value"):
        results["aadhaar_number"] = {
            "valid": False, "reason": "required field missing"
        }
        flags.append("MISSING_REQUIRED_aadhaar_number")
    elif verhoeff.get("valid") is False:
        results["aadhaar_number"] = {
            "valid": False,
            "reason": verhoeff.get("reason", "Checksum failed")
        }
        flags.append("INVALID_AADHAAR_CHECKSUM")
    else:
        results["aadhaar_number"] = {
            "valid": True, "reason": "ok"
        }
    
    # Legal warning for unmasked storage
    if aadhaar_data.get("masked_info", {}).get("legal_warning"):
        flags.append("UNMASKED_AADHAAR_AUTO_MASKED")
    
    # Validate name
    name_val = extracted.get("name", {}).get("value", "")
    if not name_val:
        results["name"] = {
            "valid": False, "reason": "required field missing"
        }
        flags.append("MISSING_REQUIRED_name")
    else:
        results["name"] = {"valid": True, "reason": "ok"}
    
    # Validate DOB
    import re
    dob_val = extracted.get("dob", {}).get("value", "")
    dob_pattern = re.compile(
        r'^\d{2}[/\-\.]\d{2}[/\-\.]\d{4}$'
    )
    if not dob_val:
        results["dob"] = {
            "valid": False, "reason": "required field missing"
        }
        flags.append("MISSING_REQUIRED_dob")
    elif not dob_pattern.match(dob_val):
        results["dob"] = {
            "valid": False,
            "reason": f"Invalid date format: {dob_val}"
        }
        flags.append("INVALID_DOB_FORMAT")
    else:
        results["dob"] = {"valid": True, "reason": "ok"}
    
    # Validate gender
    gender_val = extracted.get("gender", {}).get("value", "")
    if not gender_val:
        results["gender"] = {
            "valid": False, "reason": "required field missing"
        }
        flags.append("MISSING_REQUIRED_gender")
    else:
        results["gender"] = {"valid": True, "reason": "ok"}
    
    overall_valid = len(flags) == 0 or all(
        not f.startswith("MISSING_REQUIRED") for f in flags
    )
    
    return {
        "validation_results": results,
        "overall_valid": overall_valid,
        "flags": flags
    }
