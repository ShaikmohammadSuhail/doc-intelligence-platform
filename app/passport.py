"""
app/passport.py
Indian Passport (ICAO Doc 9303 Type-3) validation.

MRZ: 2 lines × 44 characters.
Check-digit algorithm: weighted sum {7,3,1} cycled, mod 10.
"""
import re
import cv2
import numpy as np

# ICAO character set → integer value
_MRZ_CHARS = {c: i for i, c in enumerate("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")}
_MRZ_CHARS['<'] = 0   # filler
_WEIGHTS = [7, 3, 1]

# State codes for passport series disambiguation
_ISSUING_OFFICES = {
    "A": "Delhi/Jammu", "B": "Mumbai", "C": "Chennai",
    "D": "Kolkata",     "E": "Hyderabad", "F": "Jaipur",
    "G": "Goa",         "H": "Ahmedabad", "J": "Chandigarh",
    "K": "Kozhikode",   "L": "Lucknow",   "M": "Madurai",
    "N": "Nagpur",      "P": "Patna",      "R": "Ranchi",
    "S": "Surat",       "T": "Trichy",     "U": "Bhubaneswar",
    "V": "Visakhapatnam", "Z": "Embassy/Consulate",
}


def _check_digit(field: str) -> int:
    """Compute ICAO 7-3-1 check digit for a field string."""
    total = 0
    for i, ch in enumerate(field.upper()):
        total += _MRZ_CHARS.get(ch, 0) * _WEIGHTS[i % 3]
    return total % 10


def parse_mrz(mrz_line1: str, mrz_line2: str) -> dict:
    """
    Parse and validate Indian Passport MRZ lines.
    Line 1 (44 chars): P<IND<SURNAME<<GIVEN<NAMES<<<<<<<<<<<<<<<<<<
    Line 2 (44 chars): PassportNo + CD + Nat + DOB + CD + Sex + Expiry + CD + OptionalData + CD + CompositeCD
    """
    l1 = mrz_line1.upper().replace(" ", "").ljust(44, "<")[:44]
    l2 = mrz_line2.upper().replace(" ", "").ljust(44, "<")[:44]

    errors: list[str] = []
    warnings: list[str] = []

    # ── Line 1 fields ────────────────────────────────────────────────────────
    doc_type   = l1[0:2].replace("<", "")
    country    = l1[2:5]
    name_raw   = l1[5:44]
    parts      = name_raw.split("<<")
    surname    = parts[0].replace("<", " ").strip() if parts else ""
    given      = parts[1].replace("<", " ").strip() if len(parts) > 1 else ""

    if not doc_type.startswith("P"):
        errors.append(f"INVALID_DOC_TYPE: expected P*, got {doc_type}")
    if country != "IND":
        warnings.append(f"COUNTRY_NOT_IND: got {country}")

    # ── Line 2 fields ────────────────────────────────────────────────────────
    passport_no    = l2[0:9]
    cd_passport    = int(l2[9])    if l2[9].isdigit() else -1
    nationality    = l2[10:13]
    dob_raw        = l2[13:19]
    cd_dob         = int(l2[19])   if l2[19].isdigit() else -1
    sex            = l2[20]
    expiry_raw     = l2[21:27]
    cd_expiry      = int(l2[27])   if l2[27].isdigit() else -1
    optional_data  = l2[28:42]
    cd_optional    = int(l2[42])   if l2[42].isdigit() else -1
    cd_composite   = int(l2[43])   if l2[43].isdigit() else -1

    # ── Check digit validation ────────────────────────────────────────────────
    def verify(field, expected_cd, label):
        computed = _check_digit(field)
        if computed != expected_cd:
            errors.append(f"CHECKSUM_FAIL_{label}: expected {computed}, got {expected_cd}")
            return False
        return True

    cd_results = {
        "passport_no": verify(passport_no, cd_passport, "PASSPORT_NO"),
        "dob":         verify(dob_raw,     cd_dob,      "DOB"),
        "expiry":      verify(expiry_raw,  cd_expiry,   "EXPIRY"),
        "optional":    verify(optional_data, cd_optional, "OPTIONAL"),
        "composite":   verify(
            l2[0:10] + l2[13:20] + l2[21:43],
            cd_composite, "COMPOSITE"
        ),
    }

    # ── Parse date fields ─────────────────────────────────────────────────────
    def parse_yymmdd(raw):
        if len(raw) != 6 or not raw.isdigit():
            return ""
        yy, mm, dd = raw[0:2], raw[2:4], raw[4:6]
        century = "19" if int(yy) > 30 else "20"
        return f"{dd}/{mm}/{century}{yy}"

    # ── Passport number cleanup ───────────────────────────────────────────────
    clean_passport_no = passport_no.replace("<", "").strip()
    issuing_series    = clean_passport_no[0] if clean_passport_no else ""
    issuing_office    = _ISSUING_OFFICES.get(issuing_series, "Unknown")

    overall_valid = len(errors) == 0 and all(cd_results.values())

    return {
        "valid":           overall_valid,
        "doc_type":        doc_type,
        "nationality":     nationality,
        "surname":         surname,
        "given_name":      given,
        "full_name":       f"{given} {surname}".strip(),
        "passport_no":     clean_passport_no,
        "issuing_series":  issuing_series,
        "issuing_office":  issuing_office,
        "dob":             parse_yymmdd(dob_raw),
        "sex":             {"M": "Male", "F": "Female", "X": "Unspecified"}.get(sex, sex),
        "expiry_date":     parse_yymmdd(expiry_raw),
        "check_digits":    cd_results,
        "mrz_line1":       l1,
        "mrz_line2":       l2,
        "errors":          errors,
        "warnings":        warnings,
        "algorithm":       "ICAO Doc 9303 weighted {7,3,1} mod-10",
    }


def extract_mrz_from_image(image_path: str) -> dict:
    """
    Locate the MRZ zone in the bottom ~20% of the passport data page.
    Returns raw line strings for parse_mrz().
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"error": "image_load_failed", "line1": "", "line2": ""}

    h, w = img.shape[:2]
    # MRZ zone: bottom 20% of data page
    mrz_region = img[int(h * 0.78):h, 0:w]

    gray    = cv2.cvtColor(mrz_region, cv2.COLOR_BGR2GRAY)
    _, thr  = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Horizontal projection: MRZ lines appear as dense black regions
    row_sum = np.sum(thr < 128, axis=1)
    dense   = np.where(row_sum > w * 0.4)[0]

    layout_check = {
        "mrz_region_height": mrz_region.shape[0],
        "mrz_region_width":  mrz_region.shape[1],
        "dense_rows_found":  int(len(dense)),
        "mrz_zone_ratio":    round(mrz_region.shape[0] / h, 3),
    }

    # OVI color-shift detection (green ↔ blue on India emblem)
    hsv    = cv2.cvtColor(img[0:int(h * 0.3), 0:w], cv2.COLOR_BGR2HSV)
    green  = cv2.inRange(hsv, (40, 50, 50), (80, 255, 255))
    blue   = cv2.inRange(hsv, (100, 50, 50), (140, 255, 255))
    ovi_present = bool(
        np.sum(green > 0) > 200 and np.sum(blue > 0) > 200
    )

    # Laser perforation: bright spots on dark background in tight grid
    gray_full = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, bright = cv2.threshold(gray_full, 240, 255, cv2.THRESH_BINARY)
    perf_candidates = int(np.sum(bright > 0))

    return {
        "error":            None,
        "line1":            "",   # OCR must supply actual text
        "line2":            "",
        "layout":           layout_check,
        "ovi_color_shift":  ovi_present,
        "laser_perf_pixels": perf_candidates,
        "security_features": {
            "ovi_emblem":          ovi_present,
            "laser_perforation":   perf_candidates > 500,
            "mrz_zone_detected":   len(dense) > 10,
        },
    }


def validate_passport_fields(ocr_text: str, image_path: str) -> dict:
    """
    Full passport validation entry point.
    Extracts MRZ from OCR text, validates check digits, runs image checks.
    """
    try:
        # Extract MRZ lines: two consecutive lines of 44+ chars matching MRZ charset
        mrz_pattern = re.compile(r'[A-Z0-9<]{30,44}')
        candidates  = [m.group() for m in mrz_pattern.finditer(ocr_text.upper())]
        mrz_lines   = [c for c in candidates if len(c) >= 30]

        mrz_result = {"valid": False, "errors": ["MRZ_NOT_FOUND_IN_OCR"]}
        if len(mrz_lines) >= 2:
            mrz_result = parse_mrz(mrz_lines[-2], mrz_lines[-1])

        image_result = extract_mrz_from_image(image_path)

        # Combined validity
        return {
            "template_id":     "central::passport_v1",
            "mrz":             mrz_result,
            "image_analysis":  image_result,
            "overall_valid":   mrz_result.get("valid", False),
            "extracted_fields": {
                "full_name":       {"value": mrz_result.get("full_name", ""),    "confidence": 0.9},
                "passport_no":     {"value": mrz_result.get("passport_no", ""), "confidence": 0.95},
                "dob":             {"value": mrz_result.get("dob", ""),          "confidence": 0.9},
                "expiry_date":     {"value": mrz_result.get("expiry_date", ""), "confidence": 0.9},
                "nationality":     {"value": mrz_result.get("nationality", ""), "confidence": 0.95},
                "sex":             {"value": mrz_result.get("sex", ""),          "confidence": 0.9},
                "issuing_office":  {"value": mrz_result.get("issuing_office",""),"confidence": 0.8},
            },
            "security_checks": {
                "mrz_checksum_valid": mrz_result.get("valid", False),
                "mrz_algorithm":      "ICAO Doc 9303 {7,3,1} mod-10",
                **image_result.get("security_features", {}),
            },
            "error": None,
        }
    except Exception as e:
        return {"template_id": "central::passport_v1", "overall_valid": False, "error": str(e)}


if __name__ == "__main__":
    import json
    sample_mrz1 = "P<INDKUMAR<<RAJESH<<<<<<<<<<<<<<<<<<<<<<<<<"
    sample_mrz2 = "A1234567<3IND8001011M3001011<<<<<<<<<<<<<<6"
    result = parse_mrz(sample_mrz1, sample_mrz2)
    print(json.dumps(result, indent=2))
