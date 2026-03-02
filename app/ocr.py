"""
ocr.py — EasyOCR wrapper with lightweight image enhancement.

Multi-pass strategy:
  Pass 1: enhanced image   (Lanczos upscale + CLAHE + bilateral + unsharp)
  Pass 2: binarized image  (aggressive pass — only when pass-1 confidence < 0.45)

The best-confidence result is returned.
"""

import os

import easyocr

_reader = None


def get_reader():
    global _reader
    if _reader is None:
        # Hindi included so Telugu-script docs with Devanagari labels still OCR
        _reader = easyocr.Reader(["en", "hi"], gpu=False)
    return _reader


def _pdf_first_page_to_image(pdf_path: str) -> str:
    """
    Convert the first page of a PDF to a JPEG image.

    Strategy (in order of preference):
      1. pypdfium2  — pure Python, bundled renderer, no system deps needed
      2. pdf2image  — requires poppler system binaries (fallback)
    """
    os.makedirs("./data/uploads", exist_ok=True)
    output = os.path.join(
        "./data/uploads",
        os.path.basename(pdf_path).rsplit(".", 1)[0] + "_page1.jpg",
    )

    # ── Option 1: pypdfium2 (preferred — no system poppler needed) ────────────
    try:
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(pdf_path)
        if len(doc) == 0:
            return ""
        page = doc[0]
        # 300 DPI equivalent: scale = dpi / 72
        bitmap = page.render(scale=300 / 72, rotation=0)
        pil_image = bitmap.to_pil()
        pil_image.save(output, "JPEG", quality=95)
        doc.close()
        print(f"[ocr] PDF → image via pypdfium2: {output}")
        return output
    except Exception as _pdfium_err:
        print(f"[ocr] pypdfium2 failed ({_pdfium_err}), trying pdf2image...")

    # ── Option 2: pdf2image + poppler (fallback) ──────────────────────────────
    try:
        from pdf2image import convert_from_path

        pages = convert_from_path(pdf_path, dpi=250, first_page=1, last_page=1)
        if not pages:
            return ""
        pages[0].save(output, "JPEG", quality=95)
        print(f"[ocr] PDF → image via pdf2image: {output}")
        return output
    except Exception as _p2i_err:
        print(f"[ocr] pdf2image also failed: {_p2i_err}")
        return ""


def _run_easyocr(reader, img_path: str) -> dict:
    """Run EasyOCR on a single image path and return parsed result dict."""
    results = reader.readtext(img_path, detail=1)

    if not results:
        return {
            "text": "",
            "tokens": [],
            "confidence": 0.0,
            "engine_used": "easyocr",
            "error": None,
        }

    tokens = []
    for (bbox, text, conf) in results:
        x1 = int(bbox[0][0])
        y1 = int(bbox[0][1])
        x2 = int(bbox[2][0])
        y2 = int(bbox[2][1])
        tokens.append(
            {
                "text": str(text),
                "confidence": float(conf),
                "bbox": [x1, y1, x2 - x1, y2 - y1],
                "x": x1,
                "y": y1,
                "width": x2 - x1,
                "height": y2 - y1,
            }
        )

    tokens.sort(key=lambda t: t["y"])
    full_text = " ".join(t["text"] for t in tokens)

    valid = [t["confidence"] for t in tokens if t["confidence"] > 0.1]
    avg = sum(valid) / len(valid) if valid else 0.0
    mx = max(t["confidence"] for t in tokens) if tokens else 0.0
    conf_score = round(max(avg, mx * 0.6), 3)

    return {
        "text": full_text,
        "tokens": tokens,
        "confidence": conf_score,
        "engine_used": "easyocr",
        "error": None,
    }


def run_ocr(file_path: str, file_type: str) -> dict:
    try:
        target_path = file_path
        if file_type == "pdf":
            page_img = _pdf_first_page_to_image(file_path)
            if not page_img:
                return {
                    "text": "",
                    "tokens": [],
                    "confidence": 0.0,
                    "engine_used": "easyocr",
                    "error": "pdf_conversion_failed",
                }
            target_path = page_img

        # ── Image enhancement (lightweight, no ML models) ──────────────────
        try:
            from app.image_enhance import enhance_for_ocr, enhance_and_binarize
            enhanced_path = enhance_for_ocr(target_path)
        except Exception as _enh_err:
            print(f"[ocr] enhance skipped: {_enh_err}")
            enhanced_path = target_path

        reader = get_reader()

        # Pass 1: standard enhancement
        result = _run_easyocr(reader, enhanced_path)

        # Pass 2: aggressive binarization fallback for very low confidence
        if result["confidence"] < 0.45:
            try:
                from app.image_enhance import enhance_and_binarize
                bin_path = enhance_and_binarize(target_path)
                result2 = _run_easyocr(reader, bin_path)
                if result2["confidence"] > result["confidence"]:
                    result = result2
                    result["engine_used"] = "easyocr_binarized"
            except Exception as _bin_err:
                print(f"[ocr] binarized pass skipped: {_bin_err}")

        return result

    except Exception as e:
        return {
            "text": "",
            "tokens": [],
            "confidence": 0.0,
            "engine_used": "easyocr_error",
            "error": str(e),
        }


if __name__ == "__main__":
    sample = "./data/samples/my_pan.jpg"
    out = run_ocr(sample, "image")
    print("engine:", out.get("engine_used"))
    print("confidence:", out.get("confidence"))
    print("tokens:", len(out.get("tokens", [])))
    print("text snippet:", out.get("text", "")[:200])
