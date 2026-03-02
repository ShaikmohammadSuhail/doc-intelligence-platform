"""
app/quality_gate.py
Document quality validation before processing.
Rejects unusable uploads early to save processing cycles.
"""
import cv2
import numpy as np
import os
import json
from typing import Dict, Any, List


def check_upload_quality(image_path: str) -> Dict[str, Any]:
    """
    Validate image quality before OCR processing.

    PDFs and TIFF files are passed through immediately — their first page is
    converted to an image inside ocr.py, so we can't quality-check them here.
    """
    # ── Pass-through for non-image formats ────────────────────────────────────
    ext = os.path.splitext(image_path)[-1].lower()
    if ext in (".pdf", ".tiff", ".tif"):
        return {
            "usable": True,
            "reject_reason": None,
            "metrics": {},
            "suggestions": [],
            "quality_score": 0.7,  # assume ok; OCR will handle it
        }

    try:
        # Load image
        img = cv2.imread(image_path)
        if img is None:
            # Try Pillow as fallback (handles WEBP and some exotic formats)
            try:
                from PIL import Image as _Img
                import numpy as _np
                pil_img = _Img.open(image_path).convert("RGB")
                img = _np.array(pil_img)[:, :, ::-1]  # RGB → BGR
            except Exception:
                pass

        if img is None:
            return {
                "usable": False,
                "reject_reason": "image_load_failed",
                "metrics": {},
                "suggestions": ["File may be corrupted or in an unsupported format. Please upload JPG, PNG, WEBP, or PDF."],
            }
        
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Calculate metrics
        metrics = {
            "width": w,
            "height": h,
            "blur_score": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
            "brightness": float(np.mean(gray) / 255.0),
            "contrast": float(np.std(gray) / 128.0),
            "has_document_edges": _detect_document_edges(gray)
        }
        
        # Quality checks
        checks = []
        suggestions = []
        
        # 1. Minimum resolution check
        if w < 400 or h < 300:
            checks.append(("too_small", f"Image too small ({w}x{h}). Minimum 400x300 required."))
            suggestions.append("Upload a higher resolution image (at least 800x600 recommended).")
        
        # 2. Maximum resolution check (prevent memory issues)
        if w > 8000 or h > 8000:
            checks.append(("too_large", f"Image too large ({w}x{h}). Maximum 8000x8000 allowed."))
            suggestions.append("Image resolution too high. Please upload a smaller image.")
        
        # 3. Blur check
        if metrics["blur_score"] < 50:
            checks.append(("too_blurry", f"Image too blurry (score: {metrics['blur_score']:.1f})."))
            suggestions.append("Image is blurry. Take photo in good lighting with steady hands.")
        elif metrics["blur_score"] < 100:
            suggestions.append("Image is slightly blurry. For best results, use better lighting.")
        
        # 4. Darkness check
        if metrics["brightness"] < 0.15:
            checks.append(("too_dark", f"Image too dark (brightness: {metrics['brightness']:.2f})."))
            suggestions.append("Image is too dark. Take photo with better lighting or turn on flash.")
        
        # 5. Overexposure check
        if metrics["brightness"] > 0.95:
            checks.append(("too_bright", f"Image overexposed (brightness: {metrics['brightness']:.2f})."))
            suggestions.append("Image is too bright/overexposed. Avoid direct light on document.")
        
        # 6. Low contrast check
        if metrics["contrast"] < 0.1:
            checks.append(("low_contrast", f"Low contrast (score: {metrics['contrast']:.2f})."))
            suggestions.append("Document has low contrast. Ensure document is clearly visible.")
        
        # 7. Document edge detection (optional warning)
        if not metrics["has_document_edges"]:
            suggestions.append("Document edges not clearly detected. Ensure full document is visible.")
        
        # Determine usability
        critical_issues = [c for c in checks if c[0] in ["image_load_failed", "too_blurry", "too_dark", "too_small"]]
        
        if critical_issues:
            return {
                "usable": False,
                "reject_reason": critical_issues[0][0],
                "reject_message": critical_issues[0][1],
                "metrics": metrics,
                "suggestions": suggestions
            }
        
        return {
            "usable": True,
            "reject_reason": None,
            "metrics": metrics,
            "suggestions": suggestions,
            "quality_score": _calculate_quality_score(metrics)
        }
        
    except Exception as e:
        return {
            "usable": False,
            "reject_reason": "quality_check_error",
            "reject_message": str(e),
            "metrics": {},
            "suggestions": ["Unable to analyze image. Please try again with a different file."]
        }


def _detect_document_edges(gray_img: np.ndarray) -> bool:
    """Detect if image likely contains a document with edges."""
    try:
        # Use Canny edge detection
        edges = cv2.Canny(gray_img, 50, 150)
        
        # Find contours
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        if not contours:
            return False
        
        # Look for large rectangular contours (likely document)
        h, w = gray_img.shape
        img_area = h * w
        
        for cnt in contours:
            area = cv2.contourArea(cnt)
            # Check if contour is significant portion of image (5% to 95%)
            if 0.05 * img_area < area < 0.95 * img_area:
                peri = cv2.arcLength(cnt, True)
                approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
                # Rectangle has 4 corners
                if len(approx) == 4:
                    return True
        
        return False
    except Exception:
        return False


def _calculate_quality_score(metrics: Dict) -> float:
    """Calculate overall quality score 0.0-1.0."""
    if not metrics:
        return 0.0
    
    # Normalize scores
    blur_score = min(metrics.get("blur_score", 0) / 200.0, 1.0)  # 200+ is excellent
    brightness_score = 1.0 - abs(metrics.get("brightness", 0.5) - 0.5) * 2  # 0.5 is ideal
    contrast_score = min(metrics.get("contrast", 0) / 0.5, 1.0)  # 0.5+ is excellent
    
    # Weighted average
    score = (blur_score * 0.4 + brightness_score * 0.3 + contrast_score * 0.3)
    return round(score, 2)


def auto_enhance_image(image_path: str) -> str:
    """
    Auto-enhance image for better OCR if quality is borderline.
    Returns path to enhanced image (same path for PDFs/unsupported formats).
    """
    ext = os.path.splitext(image_path)[-1].lower()
    if ext in (".pdf", ".tiff", ".tif"):
        return image_path  # handled by OCR's PDF converter

    try:
        img = cv2.imread(image_path)
        if img is None:
            return image_path
        
        h, w = img.shape[:2]
        
        # Resize if too small
        if w < 800:
            scale = 800 / w
            img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        
        # Convert to LAB for CLAHE
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        
        # Apply CLAHE
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l = clahe.apply(l)
        
        # Merge back
        enhanced = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)
        
        # Mild sharpening
        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
        enhanced = cv2.filter2D(enhanced, -1, kernel)
        
        # Save enhanced version
        base, ext = os.path.splitext(image_path)
        enhanced_path = f"{base}_enhanced{ext}"
        cv2.imwrite(enhanced_path, enhanced, [cv2.IMWRITE_JPEG_QUALITY, 92])
        
        return enhanced_path
        
    except Exception:
        return image_path


if __name__ == "__main__":
    # Test
    import sys
    test_path = sys.argv[1] if len(sys.argv) > 1 else "./data/samples/my_pan.jpg"
    result = check_upload_quality(test_path)
    print(json.dumps(result, indent=2))
