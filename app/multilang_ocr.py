import os
import re
import shutil
import pytesseract
import easyocr
import torch
from PIL import Image

# Tesseract binary path for Windows
_WIN_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(_WIN_TESSERACT):
    pytesseract.pytesseract.tesseract_cmd = _WIN_TESSERACT
else:
    from_path = shutil.which("tesseract")
    if from_path:
        pytesseract.pytesseract.tesseract_cmd = from_path

TESSERACT_LANGS = "eng+hin+tel+tam+kan+mal+guj+urd+mar+san"

# Only two profiles — baseline Hindi+English and English-only fallback.
# Running 5 profiles costs 100-200s on CPU. Two profiles cost ~20-40s total.
EASYOCR_LANG_PROFILES = [
    ['en', 'hi'],   # primary: covers PAN/Aadhaar English + Devanagari labels
    ['en'],         # fallback: pure English, faster, good for PAN numbers
]
_EASYOCR_READERS = {}
_PADDLE_OCR = None
PAN_CATEGORY_CHARS = set("PCHFATBLJG")


def _get_easyocr_reader(langs: list[str]):
    key = ",".join(langs)
    if key not in _EASYOCR_READERS:
        _EASYOCR_READERS[key] = easyocr.Reader(langs, gpu=torch.cuda.is_available())
    return _EASYOCR_READERS[key]


def _find_pan_in_text_blob(text: str) -> str:
    raw = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    if len(raw) < 10:
        return ""
    alpha_map = str.maketrans({"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B"})
    digit_map = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8"})
    for i in range(len(raw) - 9):
        c = raw[i:i + 10]
        fixed = c[:5].translate(alpha_map) + c[5:9].translate(digit_map) + c[9:].translate(alpha_map)
        if re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", fixed):
            return fixed
    return ""


def _is_valid_pan_structure(pan: str) -> bool:
    p = (pan or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", p):
        return False
    return p[3] in PAN_CATEGORY_CHARS


def _normalize_person_token(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip().upper())
    if " " in t:
        return t
    for suffix in ("SAHEB", "KUMAR", "SINGH", "DEVI", "RAO", "LAL"):
        if t.endswith(suffix) and len(t) > len(suffix) + 2:
            return f"{t[:-len(suffix)]} {suffix}"
    return t


def _run_paddle_pan_rescue(image_path: str) -> str:
    global _PADDLE_OCR
    try:
        from paddleocr import PaddleOCR
        if _PADDLE_OCR is None:
            _PADDLE_OCR = PaddleOCR(use_angle_cls=True, lang="en")
        result = _PADDLE_OCR.ocr(image_path, cls=True)
        if not result or not result[0]:
            return ""
        text_blob = " ".join(line[1][0] for line in result[0] if line and len(line) > 1 and line[1])
        pan = _find_pan_in_text_blob(text_blob)
        return pan if _is_valid_pan_structure(pan) else ""
    except Exception:
        return ""

# Surya language codes for Indian scripts
SURYA_LANGS = [
    "en", "hi", "ta", "te", "kn", 
    "ml", "gu", "ur", "mr", "sa"
]

def run_surya_ocr(image_path: str) -> dict:
    """
    Surya OCR - best multilingual model for Indian scripts.
    Trained on 90+ languages including all major Indian languages.
    """
    try:
        from surya.ocr import run_ocr as surya_run
        from surya.model.detection.model import (
            load_model as load_det_model,
            load_processor as load_det_processor
        )
        from surya.model.recognition.model import load_model as load_rec_model
        from surya.model.recognition.processor import (
            load_processor as load_rec_processor
        )
        
        det_processor = load_det_processor()
        det_model = load_det_model()
        rec_model = load_rec_model()
        rec_processor = load_rec_processor()
        
        image = Image.open(image_path).convert("RGB")
        
        predictions = surya_run(
            [image],
            [SURYA_LANGS],
            det_model, det_processor,
            rec_model, rec_processor
        )
        
        if not predictions or not predictions[0].text_lines:
            return {"text": "", "tokens": [], 
                   "confidence": 0.0, "engine": "surya"}
        
        tokens = []
        for line in predictions[0].text_lines:
            bbox = line.bbox  # [x1, y1, x2, y2]
            tokens.append({
                "text": line.text,
                "confidence": float(line.confidence),
                "bbox": [
                    int(bbox[0]), int(bbox[1]),
                    int(bbox[2] - bbox[0]),
                    int(bbox[3] - bbox[1])
                ],
                "x": int(bbox[0]),
                "y": int(bbox[1]),
                "width": int(bbox[2] - bbox[0]),
                "height": int(bbox[3] - bbox[1])
            })
        
        tokens.sort(key=lambda t: t["y"])
        full_text = " ".join(t["text"] for t in tokens)
        
        valid_confs = [t["confidence"] for t in tokens 
                      if t["confidence"] > 0.1]
        avg_conf = (sum(valid_confs) / len(valid_confs) 
                   if valid_confs else 0.0)
        
        return {
            "text": full_text,
            "tokens": tokens,
            "confidence": round(avg_conf, 3),
            "engine": "surya"
        }
        
    except ImportError:
        print("Surya not installed, falling back")
        return {"text": "", "tokens": [], 
               "confidence": 0.0, "engine": "surya_missing"}
    except Exception as e:
        print(f"Surya OCR error: {e}")
        return {"text": "", "tokens": [], 
               "confidence": 0.0, "engine": "surya_error",
               "error": str(e)}

def run_tesseract_ocr(image_path: str) -> dict:
    """
    Tesseract with all Indian language packs.
    Best for offline, no GPU needed.
    PSM 6 = assume uniform block of text (good for cards)
    OEM 3 = default engine (LSTM)
    """
    try:
        img = Image.open(image_path)
        
        # Get detailed token data with bounding boxes
        data = pytesseract.image_to_data(
            img,
            lang=TESSERACT_LANGS,
            config='--psm 6 --oem 3',
            output_type=pytesseract.Output.DICT
        )
        
        tokens = []
        for i in range(len(data['text'])):
            text = data['text'][i].strip()
            conf = int(data['conf'][i])
            
            if not text or conf < 0:
                continue
            
            x = data['left'][i]
            y = data['top'][i]
            w = data['width'][i]
            h = data['height'][i]
            
            tokens.append({
                "text": text,
                "confidence": conf / 100.0,
                "bbox": [x, y, w, h],
                "x": x,
                "y": y,
                "width": w,
                "height": h
            })
        
        tokens.sort(key=lambda t: t["y"])
        full_text = " ".join(t["text"] for t in tokens)
        
        valid_confs = [t["confidence"] for t in tokens
                      if t["confidence"] > 0.1]
        avg_conf = (sum(valid_confs) / len(valid_confs)
                   if valid_confs else 0.0)
        
        return {
            "text": full_text,
            "tokens": tokens,
            "confidence": round(avg_conf, 3),
            "engine": "tesseract"
        }
        
    except Exception as e:
        print(f"Tesseract error: {e}")
        return {"text": "", "tokens": [],
               "confidence": 0.0, "engine": "tesseract_error",
               "error": str(e)}

def run_easyocr_multilang(image_path: str) -> dict:
    """EasyOCR with Indian language support"""
    try:
        best_payload = {"text": "", "tokens": [], "confidence": 0.0, "engine": "easyocr"}
        # Try compatible language profiles; keep best confidence output.
        for langs in EASYOCR_LANG_PROFILES:
            try:
                reader = _get_easyocr_reader(langs)
                results = reader.readtext(image_path, detail=1)
                if not results:
                    continue
                tokens = []
                for (bbox, text, conf) in results:
                    x1 = int(bbox[0][0])
                    y1 = int(bbox[0][1])
                    x2 = int(bbox[2][0])
                    y2 = int(bbox[2][1])
                    norm_text = _normalize_person_token(text)
                    tokens.append({
                        "text": norm_text,
                        "confidence": float(conf),
                        "bbox": [x1, y1, x2 - x1, y2 - y1],
                        "x": x1,
                        "y": y1,
                        "width": x2 - x1,
                        "height": y2 - y1
                    })
                tokens.sort(key=lambda t: t["y"])
                valid_confs = [t["confidence"] for t in tokens if t["confidence"] > 0.1]
                avg_conf = (sum(valid_confs) / len(valid_confs) if valid_confs else 0.0)
                max_conf = (max(t["confidence"] for t in tokens) if tokens else 0.0)
                final_conf = max(avg_conf, max_conf * 0.6)
                if final_conf > best_payload["confidence"]:
                    best_payload = {
                        "text": " ".join(t["text"] for t in tokens),
                        "tokens": tokens,
                        "confidence": round(final_conf, 3),
                        "engine": "easyocr",
                        "lang_profile_used": ",".join(langs),
                    }
            except Exception as profile_err:
                print(f"EasyOCR profile {langs} failed: {profile_err}")
                continue
        return best_payload
    except Exception as e:
        print(f"EasyOCR error: {e}")
        return {"text": "", "tokens": [],
               "confidence": 0.0, "engine": "easyocr_error"}


def run_easyocr_pan_focus(image_path: str) -> dict:
    """
    Focused pass for PAN: English-only + alphanumeric allowlist.
    Helps recover compact PAN tokens that multilingual pass can miss.
    """
    try:
        reader = _get_easyocr_reader(["en"])
        results = reader.readtext(
            image_path,
            detail=1,
            allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/",
            paragraph=False,
        )
        if not results:
            return {"text": "", "tokens": [], "confidence": 0.0, "engine": "easyocr_pan_focus"}
        tokens = []
        for (bbox, text, conf) in results:
            x1 = int(bbox[0][0]); y1 = int(bbox[0][1]); x2 = int(bbox[2][0]); y2 = int(bbox[2][1])
            norm_text = _normalize_person_token(text)
            tokens.append({
                "text": norm_text,
                "confidence": float(conf),
                "bbox": [x1, y1, x2 - x1, y2 - y1],
                "x": x1,
                "y": y1,
                "width": x2 - x1,
                "height": y2 - y1,
            })
        tokens.sort(key=lambda t: t["y"])
        valid_confs = [t["confidence"] for t in tokens if t["confidence"] > 0.1]
        avg_conf = (sum(valid_confs) / len(valid_confs) if valid_confs else 0.0)
        return {
            "text": " ".join(t["text"] for t in tokens),
            "tokens": tokens,
            "confidence": round(avg_conf, 3),
            "engine": "easyocr_pan_focus",
        }
    except Exception as e:
        print(f"EasyOCR PAN-focus error: {e}")
        return {"text": "", "tokens": [], "confidence": 0.0, "engine": "easyocr_pan_focus_error"}

def merge_tokens(results: list[dict]) -> list:
    """
    Merge tokens from multiple OCR engines.
    For same Y position, prefer higher confidence token.
    """
    if not results:
        return []
    
    # Use the result with most tokens as base
    best = max(results, key=lambda r: len(r.get("tokens", [])))
    return best.get("tokens", [])

def _run_paddle_full(image_path: str) -> dict:
    """
    Full PaddleOCR — returns text, tokens with bounding boxes, confidence.
    Fastest engine (~5-10s on CPU). Used as primary.
    """
    global _PADDLE_OCR
    try:
        from paddleocr import PaddleOCR
        if _PADDLE_OCR is None:
            _PADDLE_OCR = PaddleOCR(
                use_angle_cls=True, lang="en",
            )
        result = _PADDLE_OCR.ocr(image_path, cls=True)
        if not result or not result[0]:
            return {"text": "", "tokens": [], "confidence": 0.0, "engine": "paddleocr"}
        tokens = []
        for line in result[0]:
            if not line or len(line) < 2 or not line[1]:
                continue
            bbox = line[0]
            text, conf = line[1]
            x1 = int(bbox[0][0]); y1 = int(bbox[0][1])
            x2 = int(bbox[2][0]); y2 = int(bbox[2][1])
            tokens.append({
                "text": text,
                "confidence": float(conf),
                # 4-point format required by extractor.py _group_tokens_into_lines
                "bbox": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                "x": x1, "y": y1,
                "width": x2 - x1, "height": y2 - y1,
            })
        tokens.sort(key=lambda t: t["y"])
        valid_confs = [t["confidence"] for t in tokens if t["confidence"] > 0.1]
        avg_conf = sum(valid_confs) / len(valid_confs) if valid_confs else 0.0
        return {
            "text": " ".join(t["text"] for t in tokens),
            "tokens": tokens,
            "confidence": round(avg_conf, 3),
            "engine": "paddleocr",
        }
    except Exception as e:
        print(f"PaddleOCR full error: {e}")
        return {"text": "", "tokens": [], "confidence": 0.0, "engine": "paddleocr_error"}


def _run_easyocr_single(image_path: str, langs: list) -> dict:
    """Run one EasyOCR language profile, return structured result."""
    try:
        reader = _get_easyocr_reader(langs)
        results = reader.readtext(image_path, detail=1)
        if not results:
            return {"text": "", "tokens": [], "confidence": 0.0, "engine": "easyocr"}
        tokens = []
        for (bbox, text, conf) in results:
            x1 = int(bbox[0][0]); y1 = int(bbox[0][1])
            x2 = int(bbox[2][0]); y2 = int(bbox[2][1])
            tokens.append({
                "text": _normalize_person_token(text),
                "confidence": float(conf),
                # 4-point format required by extractor.py _group_tokens_into_lines
                "bbox": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                "x": x1, "y": y1,
                "width": x2 - x1, "height": y2 - y1,
            })
        tokens.sort(key=lambda t: t["y"])
        valid_confs = [t["confidence"] for t in tokens if t["confidence"] > 0.1]
        avg_conf = sum(valid_confs) / len(valid_confs) if valid_confs else 0.0
        max_conf = max((t["confidence"] for t in tokens), default=0.0)
        final_conf = max(avg_conf, max_conf * 0.6)
        return {
            "text": " ".join(t["text"] for t in tokens),
            "tokens": tokens,
            "confidence": round(final_conf, 3),
            "engine": "easyocr",
            "lang_profile": ",".join(langs),
        }
    except Exception as e:
        print(f"EasyOCR {langs} error: {e}")
        return {"text": "", "tokens": [], "confidence": 0.0, "engine": "easyocr_error"}


def _pan_rescue(result: dict, image_path: str) -> dict:
    """Append a recovered PAN token if the result text lacks a valid PAN."""
    if re.search(r"[A-Z]{5}[0-9]{4}[A-Z]", result.get("text", "").upper()):
        return result  # PAN already present
    paddle_pan = _run_paddle_pan_rescue(image_path)
    pan_focus  = run_easyocr_pan_focus(image_path)
    pan_cand   = _find_pan_in_text_blob(pan_focus.get("text", ""))
    final_pan  = paddle_pan if _is_valid_pan_structure(paddle_pan) else (
                 pan_cand   if _is_valid_pan_structure(pan_cand)   else "")
    if final_pan:
        result = dict(result)
        result["text"] = f"{result.get('text','')} {final_pan}".strip()
        result["tokens"] = list(result.get("tokens", [])) + [{
            "text": final_pan, "confidence": 0.99,
            "bbox": [0, 0, 0, 0], "x": 0, "y": 0, "width": 0, "height": 0,
        }]
        result["confidence"] = round(max(result.get("confidence", 0.0), 0.68), 3)
        result["pan_rescued"] = True
    return result


def _fast_preprocess(image_path: str) -> str:
    """
    Lightweight preprocessing: gentle resize if small + CLAHE + sharpen.
    Target < 0.5s total. No slow denoising. Returns path to preprocessed image.
    Falls back to original on any error.
    """
    try:
        import cv2
        import numpy as np
        img = cv2.imread(image_path)
        if img is None:
            return image_path

        h, w = img.shape[:2]

        # Gentle resize only if image is small — bicubic is fast (~0.1s)
        if w < 1200:
            scale = 1200 / w
            img = cv2.resize(img, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)

        # CLAHE on L channel (LAB) — improves contrast, preserves color (~0.05s)
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        l = clahe.apply(l)
        img = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)

        # Light unsharp mask — sharpens text edges (~0.02s)
        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
        img = cv2.filter2D(img, -1, kernel)

        base, ext = os.path.splitext(image_path)
        out_path = f"{base}_prep{ext or '.jpg'}"
        cv2.imwrite(out_path, img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        return out_path
    except Exception as e:
        print(f"[OCR] Preprocess failed: {e}, using original")
        return image_path


def run_multilang_ocr(image_path: str) -> dict:
    """
    Optimized OCR pipeline — target < 30s per image on CPU.

    Pre-step: fast preprocessing (resize if small + CLAHE + sharpen, ~0.3s).
    Stage 1: PaddleOCR (fast, ~5-10s) — if confidence >= 0.60, done.
    Stage 2: EasyOCR en+hi (20-30s)   — if confidence >= 0.55, done.
    Stage 3: EasyOCR en+hi+te         — Telugu fallback for South Indian docs.
    PAN rescue appended if no valid PAN found in best result.
    """
    proc_path = _fast_preprocess(image_path)
    try:
        # Stage 1: PaddleOCR — fastest, reliable for printed English
        print("[OCR] Stage 1: PaddleOCR...")
        paddle = _run_paddle_full(proc_path)
        print(f"[OCR] PaddleOCR conf={paddle['confidence']:.2f} tokens={len(paddle.get('tokens',[]))}")
        if paddle["confidence"] >= 0.60:
            paddle = _pan_rescue(paddle, image_path)
            paddle["engine_used"] = "paddleocr"
            return paddle

        # Stage 2: EasyOCR en+hi — better for Devanagari script labels
        print("[OCR] Stage 2: EasyOCR en+hi...")
        easy_hi = _run_easyocr_single(proc_path, ["en", "hi"])
        print(f"[OCR] EasyOCR en+hi conf={easy_hi['confidence']:.2f}")
        best = easy_hi if easy_hi["confidence"] >= paddle["confidence"] else paddle
        if best["confidence"] >= 0.55:
            best = _pan_rescue(best, image_path)
            best["engine_used"] = best.get("engine", "easyocr")
            return best

        # Stage 3: EasyOCR en+hi+te — Telugu fallback (South Indian Aadhaar)
        print("[OCR] Stage 3: EasyOCR en+hi+te (Telugu fallback)...")
        easy_te = _run_easyocr_single(proc_path, ["en", "hi", "te"])
        print(f"[OCR] EasyOCR en+hi+te conf={easy_te['confidence']:.2f}")
        candidates = [paddle, easy_hi, easy_te]
        best = max(candidates, key=lambda r: r["confidence"])
        if best["confidence"] == 0.0:
            best = {"text": "", "tokens": [], "confidence": 0.0, "engine": "all_low"}
        best = _pan_rescue(best, image_path)
        best["engine_used"] = best.get("engine", "unknown")
        return best
    finally:
        # Clean up preprocessed temp file
        if proc_path != image_path:
            try:
                os.unlink(proc_path)
            except Exception:
                pass
