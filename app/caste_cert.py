"""
app/caste_cert.py
AP Caste Certificate (Meeseva Integrated Service) validation.

Application ID formats:
  - CGC format:  CGCXXXXXXXXXXXX  (15 chars: CGC + 12 alphanumeric)
  - IC format:   ICXXXXXXXXXXXXX  (15 chars: IC  + 13 alphanumeric)

Digital signature: officer-signed via AP CGG (Centre for Good Governance).
Verification URL:  https://onlineap.meeseva.gov.in/Verify?appId=<ID>
"""
import re
import hashlib
import cv2
import numpy as np

_CGC_PATTERN = re.compile(r'\bCGC([A-Z0-9]{12})\b', re.IGNORECASE)
_IC_PATTERN  = re.compile(r'\bIC([A-Z0-9]{13})\b',  re.IGNORECASE)
_BARCODE_URL = re.compile(r'https?://onlineap\.meeseva\.gov\.in[^\s]*', re.IGNORECASE)

_MEESEVA_VERIFY_BASE = "https://onlineap.meeseva.gov.in/Verify"

# Known caste categories in AP certificate system
_CASTE_CATEGORIES = {
    "SC": "Scheduled Caste",
    "ST": "Scheduled Tribe",
    "BC-A": "Backward Class A",
    "BC-B": "Backward Class B",
    "BC-C": "Backward Class C",
    "BC-D": "Backward Class D",
    "BC-E": "Backward Class E",
    "OC":   "Open Category (General)",
    "EWS":  "Economically Weaker Section",
}


def validate_application_id(app_id: str) -> dict:
    """
    Validate Meeseva Application ID.
    CGC format: CGC + 12 alphanumeric chars (total 15)
    IC  format: IC  + 13 alphanumeric chars (total 15)
    """
    raw = re.sub(r'[\s\-]', '', (app_id or "").upper())

    if not raw:
        return {"valid": False, "reason": "Application ID is empty", "app_id": ""}

    # Try CGC prefix
    m_cgc = re.fullmatch(r'(CGC)([A-Z0-9]{12})', raw)
    if m_cgc:
        serial = m_cgc.group(2)
        return {
            "valid":        True,
            "app_id":       raw,
            "prefix":       "CGC",
            "serial":       serial,
            "format":       "CGC + 12 alphanumeric",
            "issued_via":   "Centre for Good Governance (CGG), AP",
            "verify_url":   f"{_MEESEVA_VERIFY_BASE}?appId={raw}",
            "reason":       "Valid CGC Application ID",
        }

    # Try IC prefix
    m_ic = re.fullmatch(r'(IC)([A-Z0-9]{13})', raw)
    if m_ic:
        serial = m_ic.group(2)
        return {
            "valid":        True,
            "app_id":       raw,
            "prefix":       "IC",
            "serial":       serial,
            "format":       "IC + 13 alphanumeric",
            "issued_via":   "Integrated Certificate, Meeseva AP",
            "verify_url":   f"{_MEESEVA_VERIFY_BASE}?appId={raw}",
            "reason":       "Valid IC Application ID",
        }

    return {
        "valid":  False,
        "app_id": raw,
        "reason": f"Does not match CGC or IC format (got '{raw}', len={len(raw)})",
        "expected_formats": ["CGC + 12 chars (total 15)", "IC + 13 chars (total 15)"],
    }


def extract_caste_cert_fields(ocr_text: str) -> dict:
    """Extract fields from Meeseva caste certificate OCR text."""
    # Application ID
    cgc_match = _CGC_PATTERN.search(ocr_text)
    ic_match  = _IC_PATTERN.search(ocr_text)
    if cgc_match:
        app_id = "CGC" + cgc_match.group(1).upper()
    elif ic_match:
        app_id = "IC" + ic_match.group(1).upper()
    else:
        # Fallback: any 15-char alphanumeric block
        fallback = re.search(r'\b([A-Z0-9]{15})\b', ocr_text.upper())
        app_id = fallback.group(1) if fallback else ""

    # Applicant name
    name_match = re.search(
        r'(?:name\s+of\s+(?:applicant|candidate)|applicant\s+name|this\s+is\s+to\s+certify\s+that\s+(?:sri|smt|kum|mr|ms)\.?\s*)([A-Za-z\s]{4,50})',
        ocr_text, re.IGNORECASE
    )
    name = name_match.group(1).strip().upper() if name_match else ""

    # Caste category
    category = ""
    for cat in sorted(_CASTE_CATEGORIES.keys(), key=len, reverse=True):
        if re.search(r'\b' + re.escape(cat) + r'\b', ocr_text, re.IGNORECASE):
            category = cat
            break

    # Caste name (specific sub-caste)
    caste_match = re.search(
        r'(?:belongs\s+to|community\s+of|caste(?:\s+is)?)[:\s]+([A-Za-z\s]{3,40})',
        ocr_text, re.IGNORECASE
    )
    caste_name = caste_match.group(1).strip().upper() if caste_match else ""

    # Issue date
    date_match = re.search(r'\b(\d{2}[/\-\.]\d{2}[/\-\.]\d{4})\b', ocr_text)
    issue_date = date_match.group(1).replace("-", "/").replace(".", "/") if date_match else ""

    # Verification URL from barcode
    url_match = _BARCODE_URL.search(ocr_text)
    verify_url = url_match.group() if url_match else ""

    # Officer designation
    officer_match = re.search(
        r'(?:tahsildar|mandal\s+revenue\s+officer|mro|revenue\s+divisional\s+officer|rdo)[^\n]{0,60}',
        ocr_text, re.IGNORECASE
    )
    officer = officer_match.group().strip() if officer_match else ""

    return {
        "application_id": {"value": app_id,     "confidence": 0.92 if app_id else 0.0},
        "applicant_name": {"value": name,        "confidence": 0.85 if name else 0.0},
        "caste_category": {"value": category,    "confidence": 0.90 if category else 0.0},
        "caste_name":     {"value": caste_name,  "confidence": 0.80 if caste_name else 0.0},
        "issue_date":     {"value": issue_date,  "confidence": 0.90 if issue_date else 0.0},
        "issuing_officer":{"value": officer,     "confidence": 0.75 if officer else 0.0},
        "verify_url":     {"value": verify_url,  "confidence": 0.95 if verify_url else 0.0},
    }


def detect_digital_signature_block(image_path: str) -> dict:
    """
    Detect digital signature block in Meeseva certificate.
    Genuine certificates show:
      - A rectangular signature block (bottom-right area)
      - Green check ✓ or "Digitally Signed" text
      - QR/barcode embedded in the block
    Method: Detect rectangular contour in bottom-right + barcode/QR zone.
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"signature_block_found": False, "score": 0.0}

    h, w = img.shape[:2]
    # Bottom-right quarter — where Meeseva signature block appears
    roi  = img[int(h * 0.6):h, int(w * 0.5):w]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    _, thr = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    contours, _ = cv2.findContours(thr, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    rects = []
    for c in contours:
        x, y, bw, bh = cv2.boundingRect(c)
        ar = bw / max(bh, 1)
        if bw > roi.shape[1] * 0.2 and bh > roi.shape[0] * 0.15 and 0.5 < ar < 4.0:
            rects.append((bw * bh, ar))

    # QR zone detection in bottom area
    qr_detector = cv2.QRCodeDetector()
    _, decoded, _ = qr_detector.detectAndDecode(roi)
    has_qr = bool(decoded)

    # Green ink detection (officer signature often in green)
    hsv   = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (35, 40, 40), (85, 255, 200))
    green_ratio = float(np.sum(green > 0)) / max(roi.shape[0] * roi.shape[1], 1)

    # Compute document hash for duplicate / tamper detection
    with open(image_path, "rb") as f:
        doc_hash = hashlib.sha256(f.read()).hexdigest()

    sig_score = (
        (0.4 if len(rects) > 0 else 0) +
        (0.4 if has_qr else 0) +
        min(green_ratio * 20, 0.2)
    )

    return {
        "signature_block_found": sig_score > 0.35,
        "score":                 round(sig_score, 3),
        "rectangular_blocks":    len(rects),
        "qr_in_signature_zone":  has_qr,
        "qr_decoded_url":        decoded if has_qr else "",
        "green_ink_detected":    green_ratio > 0.005,
        "doc_sha256":            doc_hash,
        "verdict":               (
            "Digital signature block detected — consistent with Meeseva certificate"
            if sig_score > 0.35
            else "No signature block detected — verify physical document"
        ),
    }


def detect_meeseva_guilloche(image_path: str) -> dict:
    """
    Detect 'MEESEVA' microtext / wavelike guilloche border on certificate.
    Method: High-frequency texture analysis along document edges.
    """
    img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return {"guilloche_detected": False, "score": 0.0}

    h, w = img.shape[:2]
    # Border strips (5% from each edge)
    border_regions = [
        img[0:int(h * 0.05), :],               # top
        img[int(h * 0.95):h, :],               # bottom
        img[:, 0:int(w * 0.05)],               # left
        img[:, int(w * 0.95):w],               # right
    ]

    scores = []
    for region in border_regions:
        if region.size == 0:
            continue
        lap_var = float(cv2.Laplacian(region, cv2.CV_64F).var())
        scores.append(min(lap_var / 300, 1.0))

    guilloche_score = sum(scores) / max(len(scores), 1)

    return {
        "guilloche_detected": guilloche_score > 0.25,
        "score":              round(guilloche_score, 3),
        "border_scores":      [round(s, 3) for s in scores],
        "verdict":            (
            "Guilloche border pattern detected — consistent with Meeseva certificate"
            if guilloche_score > 0.25
            else "No guilloche pattern — verify authenticity"
        ),
    }


def validate_caste_cert(ocr_text: str, image_path: str) -> dict:
    """Full AP Caste Certificate validation entry point."""
    try:
        extracted   = extract_caste_cert_fields(ocr_text)
        app_id_raw  = extracted["application_id"]["value"]
        app_result  = validate_application_id(app_id_raw)
        sig_block   = detect_digital_signature_block(image_path)
        guilloche   = detect_meeseva_guilloche(image_path)

        return {
            "template_id":      "state::AP::caste_cert_v1",
            "overall_valid":    app_result.get("valid", False),
            "extracted_fields": extracted,
            "app_id_validation": app_result,
            "security_checks": {
                "app_id_valid":         app_result.get("valid", False),
                "digital_sig_found":    sig_block.get("signature_block_found", False),
                "qr_in_sig_zone":       sig_block.get("qr_in_signature_zone", False),
                "guilloche_detected":   guilloche.get("guilloche_detected", False),
                "doc_hash":             sig_block.get("doc_sha256", ""),
                "verify_url":           app_result.get("verify_url", ""),
            },
            "signature_block": sig_block,
            "guilloche":       guilloche,
            "caste_categories": _CASTE_CATEGORIES,
            "error": None,
        }
    except Exception as e:
        return {"template_id": "state::AP::caste_cert_v1", "overall_valid": False, "error": str(e)}


if __name__ == "__main__":
    import json
    sample = "Application ID: CGC20240101234567 Name: RAJESH KUMAR Caste: KAPU Category: BC-D"
    print(json.dumps(validate_caste_cert(sample, "./data/samples/caste_cert.jpg"), indent=2))
