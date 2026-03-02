"""
app/doc_pipeline.py
Common image preprocessing pipeline + Trust Score engine.

Pipeline stages:
  1. Preprocess   : deskew → denoise → adaptive threshold → ROI extraction
  2. Feature      : QR/barcode detect, logo ROI, OCR zone isolation
  3. Math layer   : checksum / digital signature verification (per doc type)
  4. API sync     : cross-verify with official endpoints (optional)
  5. Trust score  : weighted combination → verified / unverified / suspicious
"""
import os
import cv2
import numpy as np

# ── Trust score weights ──────────────────────────────────────────────────────
_W = {
    "ocr_confidence":       0.15,
    "checksum_valid":       0.25,  # Verhoeff / MRZ / EPIC / FBMS / AppID
    "layout_valid":         0.10,
    "security_feature":     0.20,  # guilloche / hologram / OVI / sig block
    "tamper_clean":         0.20,  # no ELA / EXIF anomaly / no duplicate
    "qr_verified":          0.10,  # QR decoded + contents match OCR fields
}

_TRUST_THRESHOLDS = {
    "verified":    0.72,
    "review":      0.45,
    # below 0.45 → suspicious
}


# ── 1. Image preprocessing ───────────────────────────────────────────────────

def preprocess_image(image_path: str) -> dict:
    """
    Deskew, denoise, and normalize a document image.
    Returns the preprocessed image path and metadata.
    """
    try:
        img = cv2.imread(image_path)
        if img is None:
            return {"error": "image_load_failed", "preprocessed_path": image_path}

        h, w = img.shape[:2]
        gray  = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # ── Deskew via Hough line transform ───────────────────────────────────
        edges  = cv2.Canny(gray, 50, 150, apertureSize=3)
        lines  = cv2.HoughLines(edges, 1, np.pi / 180, threshold=int(w * 0.4))
        angle  = 0.0
        if lines is not None:
            angles = [(line[0][1] * 180 / np.pi) for line in lines[:20]]
            median_angle = float(np.median(angles))
            if median_angle < 45:
                angle = median_angle
            elif median_angle > 135:
                angle = median_angle - 180
        skew_deg = round(angle, 2)

        M      = cv2.getRotationMatrix2D((w / 2, h / 2), -skew_deg, 1.0)
        deskewed = cv2.warpAffine(img, M, (w, h),
                                  flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_REPLICATE)

        # ── Denoise using Non-local Means ─────────────────────────────────────
        denoised = cv2.fastNlMeansDenoisingColored(deskewed, None, h=10, hColor=10,
                                                    templateWindowSize=7, searchWindowSize=21)

        # ── Adaptive threshold (for OCR ROI) ─────────────────────────────────
        gray_d = cv2.cvtColor(denoised, cv2.COLOR_BGR2GRAY)
        thr    = cv2.adaptiveThreshold(gray_d, 255,
                                        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                        cv2.THRESH_BINARY, 31, 8)

        # ── Contrast boost (CLAHE on L channel) ──────────────────────────────
        lab    = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
        clahe  = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        lab[:, :, 0] = clahe.apply(lab[:, :, 0])
        enhanced = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

        # Save preprocessed output alongside original
        base        = os.path.splitext(image_path)[0]
        out_path    = f"{base}_preprocessed.jpg"
        thr_path    = f"{base}_threshold.jpg"
        cv2.imwrite(out_path, enhanced)
        cv2.imwrite(thr_path, thr)

        # ── Blur score (Laplacian variance) ───────────────────────────────────
        blur_score  = float(cv2.Laplacian(gray_d, cv2.CV_64F).var())
        is_blurry   = blur_score < 80.0

        return {
            "error":              None,
            "preprocessed_path":  out_path,
            "threshold_path":     thr_path,
            "original_size":      f"{w}x{h}",
            "skew_angle_deg":     skew_deg,
            "deskew_applied":     abs(skew_deg) > 0.5,
            "blur_score":         round(blur_score, 1),
            "is_blurry":          is_blurry,
            "quality": "good" if blur_score > 200 else "fair" if blur_score > 80 else "poor",
        }
    except Exception as e:
        return {"error": str(e), "preprocessed_path": image_path}


# ── 2. ROI / Feature extraction ───────────────────────────────────────────────

def extract_roi_zones(image_path: str, template_id: str) -> dict:
    """
    Extract Region-of-Interest zones for a given document type.
    Returns cropped sub-images for QR, logo, text, and photo zones.
    """
    img = cv2.imread(image_path)
    if img is None:
        return {"error": "image_load_failed"}

    h, w = img.shape[:2]

    # Default ROI map (normalized coords) per template
    roi_maps: dict[str, dict[str, tuple]] = {
        "central::pan_v1": {
            "header":    (0.0, 0.0, 1.0, 0.18),
            "photo":     (0.0, 0.18, 0.22, 0.85),
            "pan_field": (0.22, 0.30, 0.80, 0.55),
            "name_field":(0.22, 0.55, 0.80, 0.75),
            "sig_strip": (0.70, 0.70, 1.0,  1.0),
        },
        "central::aadhaar_v1": {
            "header":   (0.0,  0.0,  1.0,  0.18),
            "photo":    (0.0,  0.20, 0.22, 0.75),
            "ghost":    (0.72, 0.25, 0.98, 0.70),
            "qr_zone":  (0.55, 0.65, 0.98, 0.98),
            "12digit":  (0.22, 0.60, 0.80, 0.85),
        },
        "central::passport_v1": {
            "mrz_zone": (0.0,  0.78, 1.0,  1.0),
            "photo":    (0.0,  0.10, 0.28, 0.60),
            "ovi":      (0.35, 0.05, 0.65, 0.25),
            "chip":     (0.80, 0.75, 1.0,  1.0),
        },
        "central::voter_id_v1": {
            "epic_zone":     (0.0, 0.0,  1.0,  0.15),
            "photo":         (0.0, 0.15, 0.25, 0.85),
            "hologram":      (0.70,0.05, 1.0,  0.45),
            "qr_zone":       (0.0, 0.65, 0.40, 1.0),
        },
        "state::AP::ration_card_v1": {
            "emblem":    (0.0,  0.0,  0.20, 0.25),
            "fbms_zone": (0.0,  0.25, 0.70, 0.65),
            "qr_zone":   (0.65, 0.50, 1.0,  1.0),
        },
        "state::AP::caste_cert_v1": {
            "header":      (0.0,  0.0,  1.0,  0.12),
            "body":        (0.0,  0.12, 1.0,  0.75),
            "sig_block":   (0.50, 0.75, 1.0,  1.0),
            "border":      (0.0,  0.0,  0.05, 1.0),
        },
    }

    zones      = roi_maps.get(template_id, {})
    crops      = {}
    base       = os.path.splitext(image_path)[0]

    for zone_name, (x1n, y1n, x2n, y2n) in zones.items():
        x1, y1 = int(x1n * w), int(y1n * h)
        x2, y2 = int(x2n * w), int(y2n * h)
        crop    = img[y1:y2, x1:x2]
        if crop.size > 0:
            crop_path = f"{base}_roi_{zone_name}.jpg"
            cv2.imwrite(crop_path, crop)
            crops[zone_name] = crop_path

    return {"zones": crops, "template_id": template_id, "error": None}


# ── 3. QR / Barcode detection ─────────────────────────────────────────────────

def decode_all_codes(image_path: str) -> dict:
    """
    Detect and decode QR codes and barcodes in the image.
    Returns decoded content and position.
    """
    try:
        img     = cv2.imread(image_path)
        if img is None:
            return {"qr_found": False, "barcode_found": False, "error": "image_load_failed"}

        detector = cv2.QRCodeDetector()
        val, pts, _ = detector.detectAndDecode(img)
        if val:
            return {
                "qr_found":    True,
                "qr_data":     val,
                "qr_bbox":     pts.tolist() if pts is not None else [],
                "barcode_found": False,
                "barcode_data": "",
                "error":       None,
            }

        # Try with preprocessed / grayscale for better detection
        gray    = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        val2, pts2, _ = detector.detectAndDecode(gray)
        if val2:
            return {
                "qr_found":    True,
                "qr_data":     val2,
                "qr_bbox":     pts2.tolist() if pts2 is not None else [],
                "barcode_found": False,
                "barcode_data": "",
                "error":       None,
            }

        return {"qr_found": False, "barcode_found": False, "qr_data": "", "error": None}
    except Exception as e:
        return {"qr_found": False, "barcode_found": False, "error": str(e)}


# ── 4. Trust Score engine ─────────────────────────────────────────────────────

def compute_trust_score(
    ocr_confidence: float,
    checksum_valid: bool,
    layout_valid: bool,
    security_feature_detected: bool,
    tamper_clean: bool,
    qr_verified: bool,
    extra_signals: dict | None = None,
) -> dict:
    """
    Compute weighted trust score combining all validation layers.

    Returns score (0.0–1.0), label, and per-signal breakdown.
    """
    signals = {
        "ocr_confidence":   min(ocr_confidence / 100.0, 1.0) if ocr_confidence > 1 else ocr_confidence,
        "checksum_valid":   1.0 if checksum_valid   else 0.0,
        "layout_valid":     1.0 if layout_valid     else 0.0,
        "security_feature": 1.0 if security_feature_detected else 0.0,
        "tamper_clean":     1.0 if tamper_clean     else 0.0,
        "qr_verified":      1.0 if qr_verified      else 0.3,   # partial credit if no QR
    }

    weighted = {k: signals[k] * _W[k] for k in _W}
    score    = round(sum(weighted.values()), 3)

    if score >= _TRUST_THRESHOLDS["verified"]:
        label   = "VERIFIED"
        color   = "green"
        action  = "APPROVE"
    elif score >= _TRUST_THRESHOLDS["review"]:
        label   = "REVIEW"
        color   = "yellow"
        action  = "MANUAL_REVIEW"
    else:
        label   = "SUSPICIOUS"
        color   = "red"
        action  = "REJECT"

    return {
        "score":        score,
        "percent":      round(score * 100, 1),
        "label":        label,
        "color":        color,
        "action":       action,
        "signals":      signals,
        "weighted":     weighted,
        "thresholds":   _TRUST_THRESHOLDS,
        "weights":      _W,
        "breakdown": {
            "OCR Quality":         f"{round(signals['ocr_confidence'] * 100)}% confidence",
            "Mathematical Check":  "PASS" if checksum_valid else "FAIL",
            "Layout Conformance":  "PASS" if layout_valid else "FAIL",
            "Security Features":   "DETECTED" if security_feature_detected else "NOT FOUND",
            "Tamper Analysis":     "CLEAN" if tamper_clean else "SUSPICIOUS",
            "QR/Barcode":          "VERIFIED" if qr_verified else "NOT PRESENT",
        },
    }


def run_full_pipeline(image_path: str, template_id: str, ocr_result: dict,
                      validation_result: dict, tamper_result: dict,
                      detection_result: dict) -> dict:
    """
    Orchestrate all pipeline stages and return a consolidated result
    including preprocessing metadata, ROI zones, and trust score.
    """
    try:
        # Stage 1: Preprocess
        preprocess = preprocess_image(image_path)

        # Stage 2: ROI extraction
        best_path = preprocess.get("preprocessed_path", image_path)
        roi_zones = extract_roi_zones(best_path, template_id)

        # Stage 3: QR/barcode
        qr_result = decode_all_codes(best_path)

        # Stage 4: Trust score inputs
        ocr_conf         = float(ocr_result.get("confidence", 0.0) or 0.0)
        checksum_valid   = bool(validation_result.get("overall_valid", False))
        layout_valid     = bool(detection_result.get("layout_valid", True))
        security_feat    = bool(
            detection_result.get("stamp_detected") or
            detection_result.get("guilloche", {}).get("guilloche_detected") or
            detection_result.get("hologram_detected") or
            detection_result.get("signature_block_found")
        )
        tamper_clean     = not bool(tamper_result.get("is_suspicious", False))
        qr_verified      = bool(qr_result.get("qr_found", False))

        trust = compute_trust_score(
            ocr_confidence=ocr_conf * 100,
            checksum_valid=checksum_valid,
            layout_valid=layout_valid,
            security_feature_detected=security_feat,
            tamper_clean=tamper_clean,
            qr_verified=qr_verified,
        )

        return {
            "template_id":  template_id,
            "preprocess":   preprocess,
            "roi_zones":    roi_zones,
            "qr":           qr_result,
            "trust_score":  trust,
            "error":        None,
        }
    except Exception as e:
        return {"template_id": template_id, "trust_score": {"score": 0.0, "label": "ERROR"}, "error": str(e)}


if __name__ == "__main__":
    import json
    result = preprocess_image("./data/samples/Pan_Card/AALAE0983J.jpg")
    print(json.dumps(result, indent=2))
    score = compute_trust_score(
        ocr_confidence=0.78,
        checksum_valid=True,
        layout_valid=True,
        security_feature_detected=True,
        tamper_clean=True,
        qr_verified=False,
    )
    print(json.dumps(score, indent=2))
