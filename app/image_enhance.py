"""
image_enhance.py — Lightweight image enhancement for better OCR on low-quality docs.

Techniques used (no heavy ML models):
  1. Lanczos 2x upscaling  — for images smaller than 1200px wide
  2. CLAHE                  — adaptive contrast enhancement in LAB space
  3. Unsharp masking        — sharpens text edges
  4. Bilateral denoising    — smooths noise while keeping edges crisp
  5. Otsu binarization      — optional pass for very dark/faded documents
"""

from __future__ import annotations

import os
import tempfile

import cv2
import numpy as np


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load(file_path: str) -> np.ndarray | None:
    """Read image from disk; return None on failure."""
    img = cv2.imread(file_path)
    return img  # None if file missing


def _save_temp(img: np.ndarray, suffix: str = ".jpg") -> str:
    """Write ndarray to a temp file and return its path."""
    fd, path = tempfile.mkstemp(suffix=suffix, dir="./data/uploads")
    os.close(fd)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return path


# ---------------------------------------------------------------------------
# Enhancement steps
# ---------------------------------------------------------------------------

def _upscale(img: np.ndarray, target_min_width: int = 1200) -> np.ndarray:
    """
    Upscale small images with Lanczos interpolation.
    Only scales up — never shrinks an already large image.
    """
    h, w = img.shape[:2]
    if w >= target_min_width:
        return img
    scale = target_min_width / w
    new_w = int(w * scale)
    new_h = int(h * scale)
    return cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)


def _clahe_enhance(img: np.ndarray) -> np.ndarray:
    """
    Apply CLAHE (Contrast Limited Adaptive Histogram Equalization) on the
    L channel in LAB colour space.  Preserves colour; boosts local contrast.
    """
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    l_ch = clahe.apply(l_ch)
    enhanced = cv2.merge([l_ch, a_ch, b_ch])
    return cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)


def _unsharp_mask(img: np.ndarray, amount: float = 1.2, blur_radius: int = 3) -> np.ndarray:
    """
    Unsharp masking: sharpen = original + amount * (original - blurred).
    Strengthens text strokes without introducing large artifacts.
    """
    blurred = cv2.GaussianBlur(img, (blur_radius * 2 + 1, blur_radius * 2 + 1), 0)
    sharpened = cv2.addWeighted(img, 1 + amount, blurred, -amount, 0)
    return sharpened


def _bilateral_denoise(img: np.ndarray) -> np.ndarray:
    """
    Bilateral filter: edge-preserving noise reduction.
    Faster than NlMeans; good enough for document text.
    """
    return cv2.bilateralFilter(img, d=9, sigmaColor=60, sigmaSpace=60)


def _deskew(img: np.ndarray) -> np.ndarray:
    """
    Straighten slightly rotated documents using Hough line transform.
    Only corrects small angles (±15°) to avoid aggressive rotation.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 50:
        return img
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = 90 + angle
    if abs(angle) < 0.5 or abs(angle) > 15:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def _binarize(img: np.ndarray) -> np.ndarray:
    """
    Otsu binarization — convert to high-contrast black-and-white.
    Helps EasyOCR with very faded or low-contrast documents.
    Returns a 3-channel image so it's compatible with the rest of the pipeline.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def enhance_for_ocr(file_path: str, *, aggressive: bool = False) -> str:
    """
    Load an image, apply lightweight enhancement, save to a temp file,
    and return the path to the enhanced image.

    Parameters
    ----------
    file_path   : path to the original document image
    aggressive  : if True, also apply deskew + binarization (slower but helps
                  very degraded documents)

    Returns
    -------
    Path to enhanced image (temp file).  Falls back to original path if any
    step fails.
    """
    img = _load(file_path)
    if img is None:
        return file_path  # fallback — let OCR try the original

    try:
        # Step 1: upscale small images
        img = _upscale(img, target_min_width=1200)

        # Step 2: deskew (straighten) if enabled
        if aggressive:
            img = _deskew(img)

        # Step 3: CLAHE contrast boost
        img = _clahe_enhance(img)

        # Step 4: bilateral denoising (edge-preserving)
        img = _bilateral_denoise(img)

        # Step 5: unsharp masking to sharpen text
        img = _unsharp_mask(img, amount=1.0)

        # Step 6: optional binarization for very faded docs
        if aggressive:
            img = _binarize(img)

        return _save_temp(img)

    except Exception as exc:
        print(f"[image_enhance] enhancement failed ({exc}), using original")
        return file_path


def enhance_and_binarize(file_path: str) -> str:
    """
    Convenience wrapper — returns the aggressively-enhanced (binarized) version.
    Used as a second-pass fallback when standard OCR confidence is low.
    """
    return enhance_for_ocr(file_path, aggressive=True)


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    sample = sys.argv[1] if len(sys.argv) > 1 else "./data/samples/my_aadhaar.jpg"
    out_path = enhance_for_ocr(sample)
    print(f"Enhanced image saved to: {out_path}")

    out_path2 = enhance_and_binarize(sample)
    print(f"Aggressive (binarized) image saved to: {out_path2}")
