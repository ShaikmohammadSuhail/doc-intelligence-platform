import json
import os

import cv2
import numpy as np


def get_position(x, y, img_w, img_h) -> str:
    cx, cy = x + 10, y + 10
    v = "top" if cy < img_h // 3 else "bottom" if cy > 2 * img_h // 3 else "middle"
    hz = "left" if cx < img_w // 3 else "right" if cx > 2 * img_w // 3 else "center"
    return f"{v}-{hz}"


def detect_stamps_and_signatures(file_path: str) -> dict:
    try:
        img = cv2.imread(file_path)
        if img is None:
            return {"error": "image_load_failed", "stamp_detected": False}

        h, w = img.shape[:2]
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        masks = {
            "blue": cv2.inRange(hsv, (100, 50, 50), (130, 255, 255)),
            "red": cv2.bitwise_or(
                cv2.inRange(hsv, (0, 50, 50), (10, 255, 255)),
                cv2.inRange(hsv, (170, 50, 50), (180, 255, 255)),
            ),
            "purple": cv2.inRange(hsv, (130, 50, 50), (160, 255, 255)),
            "black": cv2.inRange(hsv, (0, 0, 0), (180, 255, 50)),
        }

        stamps = []
        for color, mask in masks.items():
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < 3000 or area > 150000:
                    continue
                perimeter = cv2.arcLength(cnt, True)
                if perimeter == 0:
                    continue
                circularity = 4 * np.pi * area / (perimeter ** 2)
                x, y, cw, ch = cv2.boundingRect(cnt)
                aspect = cw / ch if ch > 0 else 0
                if 0.4 < aspect < 2.5 and circularity > 0.3:
                    stamps.append(
                        {
                            "bbox": [x, y, cw, ch],
                            "color": color,
                            "circularity": round(circularity, 2),
                            "area": int(area),
                            "position": get_position(x, y, w, h),
                        }
                    )

        stamps = sorted(stamps, key=lambda s: s["area"], reverse=True)[:3]
        bottom = img[int(h * 0.65) :, :]
        gray_b = cv2.cvtColor(bottom, cv2.COLOR_BGR2GRAY)
        _, sig_thresh = cv2.threshold(gray_b, 100, 255, cv2.THRESH_BINARY_INV)
        sig_cnts, _ = cv2.findContours(sig_thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        signatures = []
        for cnt in sig_cnts:
            x, y, cw, ch = cv2.boundingRect(cnt)
            if cw > 80 and ch < 100 and cv2.contourArea(cnt) > 1000:
                signatures.append(
                    {
                        "bbox": [x, int(h * 0.65) + y, cw, ch],
                        "position": get_position(x, int(h * 0.65) + y, w, h),
                    }
                )

        return {
            "stamp_detected": len(stamps) > 0,
            "stamp_count": len(stamps),
            "stamps": stamps,
            "signature_detected": len(signatures) > 0,
            "signature_count": len(signatures),
            "signatures": signatures[:3],
            "error": None,
        }
    except Exception as e:
        return {
            "stamp_detected": False,
            "stamp_count": 0,
            "stamps": [],
            "signature_detected": False,
            "signature_count": 0,
            "signatures": [],
            "error": str(e),
        }


def _load_template(template_id: str) -> dict:
    try:
        for root, _, files in os.walk("./templates"):
            for file_name in files:
                if not file_name.endswith(".json"):
                    continue
                path = os.path.join(root, file_name)
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("template_id") == template_id:
                    return data
        return {}
    except Exception:
        return {}


def detect_layout_inconsistency(file_path: str, template_id: str) -> dict:
    try:
        img = cv2.imread(file_path)
        if img is None:
            return {"layout_valid": False, "flags": ["IMAGE_LOAD_FAILED"]}

        h, w = img.shape[:2]
        flags = []
        _ = _load_template(template_id)
        ratio = w / h if h > 0 else 0.0
        if template_id in ["central::pan_v1", "central::aadhaar_v1"]:
            if not (1.3 < ratio < 1.9):
                flags.append("WRONG_ASPECT_RATIO")

        if w < 300 or h < 200:
            flags.append("LOW_RESOLUTION")

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        edge_density = np.count_nonzero(edges) / (w * h) if w * h > 0 else 0.0
        if edge_density < 0.01:
            flags.append("LOW_EDGE_DENSITY")

        return {
            "layout_valid": len(flags) == 0,
            "aspect_ratio": round(ratio, 2),
            "resolution": f"{w}x{h}",
            "edge_density": round(float(edge_density), 4),
            "flags": flags,
        }
    except Exception:
        return {"layout_valid": False, "flags": ["IMAGE_LOAD_FAILED"]}


def decode_qr_crosscheck(image_path: str, ocr_name: str, ocr_pan: str) -> dict:
    try:
        img = cv2.imread(image_path)
        if img is None:
            return {
                "qr_found": False,
                "qr_data": "",
                "name_matches_qr": False,
                "pan_matches_qr": False,
                "authenticity_verdict": "QR_NOT_FOUND",
                "verdict_reason": "Image could not be loaded",
            }
        detector = cv2.QRCodeDetector()
        qr_data, bbox, _ = detector.detectAndDecode(img)
        has_qr = bool(qr_data and str(qr_data).strip())
        if not has_qr:
            return {
                "qr_found": False,
                "qr_data": "",
                "name_matches_qr": False,
                "pan_matches_qr": False,
                "authenticity_verdict": "QR_NOT_FOUND",
                "verdict_reason": "QR not detected or unreadable",
            }
        qr_text = str(qr_data)
        norm_qr = qr_text.lower()
        norm_name = (ocr_name or "").strip().lower()
        norm_pan = (ocr_pan or "").strip().upper()
        name_matches = bool(norm_name) and norm_name in norm_qr
        pan_matches = bool(norm_pan) and norm_pan in qr_text.upper()
        authentic = name_matches and pan_matches
        return {
            "qr_found": True,
            "qr_data": qr_text,
            "name_matches_qr": name_matches,
            "pan_matches_qr": pan_matches,
            "authenticity_verdict": "AUTHENTIC" if authentic else "MISMATCH",
            "verdict_reason": "QR data matches OCR name and PAN" if authentic else "QR data does not fully match OCR fields",
        }
    except Exception as e:
        return {
            "qr_found": False,
            "qr_data": "",
            "name_matches_qr": False,
            "pan_matches_qr": False,
            "authenticity_verdict": "QR_NOT_FOUND",
            "verdict_reason": str(e),
        }


if __name__ == "__main__":
    print(detect_stamps_and_signatures("./data/samples/pan_sample_1.jpg"))
    print(detect_layout_inconsistency("./data/samples/pan_sample_1.jpg", "central::pan_v1"))
    print(
        decode_qr_crosscheck(
            "./data/samples/pan_sample_1.jpg", "SHAIK MOHAMMAD SUHAIL", "ONMPS4325D"
        )
    )
