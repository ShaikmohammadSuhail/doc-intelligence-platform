# SKILLS.md — Reusable Code Patterns
# Copy these patterns directly. Do not reinvent them.

## SKILL 1: FastAPI Endpoint Template
```python
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Doc Intelligence API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/v1/verify")
async def verify_document(
    file: UploadFile = File(...),
    operator_id: str = "default"
):
    try:
        # call pipeline functions here
        return {"status": "success", "doc_id": "uuid"}
    except Exception as e:
        return {"status": "error", "error": str(e)}
```

## SKILL 2: PaddleOCR Init + Run (GPU-enabled, RTX 4050)
```python
from paddleocr import PaddleOCR

# Init once at module level (expensive to reload)
_paddle_ocr = None

def get_paddle_ocr():
    global _paddle_ocr
    if _paddle_ocr is None:
        _paddle_ocr = PaddleOCR(
            use_angle_cls=True,
            lang='en',
            use_gpu=True,
            show_log=False
        )
    return _paddle_ocr

def run_paddle_ocr(image_path: str) -> dict:
    ocr = get_paddle_ocr()
    result = ocr.ocr(image_path, cls=True)
    
    full_text = ""
    tokens = []
    confidences = []
    
    if result and result[0]:
        for line in result[0]:
            bbox, (text, conf) = line
            full_text += text + " "
            tokens.append({"text": text, "bbox": bbox, "confidence": conf})
            confidences.append(conf)
    
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    
    return {
        "text": full_text.strip(),
        "tokens": tokens,
        "engine_used": "paddleocr",
        "confidence": round(avg_conf, 3),
        "error": None
    }
```

## SKILL 3: EasyOCR Fallback
```python
import easyocr

_easy_reader = None

def get_easy_reader():
    global _easy_reader
    if _easy_reader is None:
        _easy_reader = easyocr.Reader(['en', 'hi'], gpu=True)
    return _easy_reader

def run_easyocr(image_path: str) -> dict:
    reader = get_easy_reader()
    result = reader.readtext(image_path, detail=1)
    
    full_text = ""
    tokens = []
    confidences = []
    
    for (bbox, text, conf) in result:
        full_text += text + " "
        tokens.append({"text": text, "bbox": bbox, "confidence": conf})
        confidences.append(conf)
    
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    
    return {
        "text": full_text.strip(),
        "tokens": tokens,
        "engine_used": "easyocr",
        "confidence": round(avg_conf, 3),
        "error": None
    }
```

## SKILL 4: OCR Ensemble (pick best result)
```python
def run_ocr_ensemble(image_path: str) -> dict:
    paddle_result = run_paddle_ocr(image_path)
    
    # Only run EasyOCR if PaddleOCR confidence is below threshold
    if paddle_result["confidence"] < 0.75:
        easy_result = run_easyocr(image_path)
        if easy_result["confidence"] > paddle_result["confidence"]:
            return easy_result
    
    return paddle_result
```

## SKILL 5: PDF to Image conversion
```python
from pdf2image import convert_from_path
import os

def pdf_to_images(pdf_path: str, output_dir: str) -> list[str]:
    pages = convert_from_path(pdf_path, dpi=200)
    image_paths = []
    base = os.path.splitext(os.path.basename(pdf_path))[0]
    
    for i, page in enumerate(pages):
        img_path = os.path.join(output_dir, f"{base}_page_{i}.jpg")
        page.save(img_path, "JPEG")
        image_paths.append(img_path)
    
    return image_paths
```

## SKILL 6: Supabase Insert + Select
```python
from supabase import create_client
import os

def get_supabase():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

def insert_document(data: dict) -> dict:
    sb = get_supabase()
    result = sb.table("documents").insert(data).execute()
    return result.data[0] if result.data else {}

def get_document(doc_id: str) -> dict:
    sb = get_supabase()
    result = sb.table("documents").select("*").eq("id", doc_id).execute()
    return result.data[0] if result.data else {}

def update_document(doc_id: str, updates: dict) -> dict:
    sb = get_supabase()
    result = sb.table("documents").update(updates).eq("id", doc_id).execute()
    return result.data[0] if result.data else {}
```

## SKILL 7: Audit Log (append-only)
```python
from datetime import datetime, timezone

def log_audit(document_id: str, action: str, actor: str, detail: dict = {}):
    sb = get_supabase()
    sb.table("audit_logs").insert({
        "document_id": document_id,
        "action": action,
        "actor": actor,
        "detail": detail,
        "created_at": datetime.now(timezone.utc).isoformat()
    }).execute()
```

## SKILL 8: OpenCV Stamp/Signature Detection
```python
import cv2
import numpy as np

def detect_stamps_and_signatures(image_path: str) -> dict:
    img = cv2.imread(image_path)
    if img is None:
        return {"stamp_detected": False, "stamp_bbox": [], 
                "signature_detected": False, "sig_bbox": [], "error": "image_load_failed"}
    
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    
    # Stamp detection: look for circular/oval shapes in lower half
    lower_half = gray[h//2:, :]
    _, thresh = cv2.threshold(lower_half, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    stamp_bbox = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if 5000 < area < 100000:  # stamp-sized blobs
            x, y, cw, ch = cv2.boundingRect(cnt)
            aspect = cw / ch if ch > 0 else 0
            if 0.6 < aspect < 1.6:  # roughly square/circular
                stamp_bbox.append([x, y + h//2, cw, ch])
    
    # Signature detection: dark horizontal strokes in bottom 30%
    bottom = gray[int(h*0.7):, :]
    _, sig_thresh = cv2.threshold(bottom, 100, 255, cv2.THRESH_BINARY_INV)
    sig_contours, _ = cv2.findContours(sig_thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    sig_bbox = []
    for cnt in sig_contours:
        x, y, cw, ch = cv2.boundingRect(cnt)
        if cw > 60 and ch < 80 and cv2.contourArea(cnt) > 800:
            sig_bbox.append([x, y + int(h*0.7), cw, ch])
    
    return {
        "stamp_detected": len(stamp_bbox) > 0,
        "stamp_bbox": stamp_bbox[:3],  # top 3
        "signature_detected": len(sig_bbox) > 0,
        "sig_bbox": sig_bbox[:3],
        "error": None
    }
```

## SKILL 9: Tamper Heuristics
```python
import piexif
import imagehash
from PIL import Image
import json, os

HASH_STORE = "./data/doc_hashes.json"

def check_tamper(file_path: str, doc_id: str) -> dict:
    flags = []
    
    # 1. EXIF anomaly check
    try:
        exif_data = piexif.load(file_path)
        software = exif_data.get("0th", {}).get(piexif.ImageIFD.Software, b"")
        if software and any(s in software.decode(errors="ignore").lower() 
                           for s in ["photoshop", "gimp", "affinity"]):
            flags.append("EXIF_EDITING_SOFTWARE_DETECTED")
    except Exception:
        pass  # non-JPEG files won't have EXIF
    
    # 2. Duplicate detection via perceptual hash
    img = Image.open(file_path)
    phash = str(imagehash.phash(img))
    
    is_duplicate = False
    hashes = {}
    if os.path.exists(HASH_STORE):
        with open(HASH_STORE) as f:
            hashes = json.load(f)
    
    for stored_id, stored_hash in hashes.items():
        if stored_id != doc_id:
            diff = imagehash.hex_to_hash(phash) - imagehash.hex_to_hash(stored_hash)
            if diff < 10:  # very similar image
                flags.append(f"POSSIBLE_DUPLICATE_OF_{stored_id}")
                is_duplicate = True
                break
    
    hashes[doc_id] = phash
    with open(HASH_STORE, "w") as f:
        json.dump(hashes, f)
    
    return {
        "is_suspicious": len(flags) > 0,
        "flags": flags,
        "exif_anomaly": "EXIF_EDITING_SOFTWARE_DETECTED" in flags,
        "is_duplicate": is_duplicate,
        "error": None
    }
```

## SKILL 10: File Ingest + Save
```python
import uuid, os, shutil
from fastapi import UploadFile

UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "./data/uploads")

async def ingest_document(file: UploadFile) -> dict:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    doc_id = str(uuid.uuid4())
    ext = os.path.splitext(file.filename)[-1].lower()
    
    if ext not in [".jpg", ".jpeg", ".png", ".pdf", ".webp"]:
        return {"error": f"Unsupported file type: {ext}"}
    
    file_type = "pdf" if ext == ".pdf" else "image"
    save_path = os.path.join(UPLOAD_DIR, f"{doc_id}{ext}")
    
    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    
    return {
        "doc_id": doc_id,
        "file_path": save_path,
        "file_type": file_type,
        "original_filename": file.filename,
        "error": None
    }
```

## SKILL 11: Rule-Based Classifier
```python
import json, os, re

TEMPLATE_DIR = "./templates"

def load_templates() -> list:
    templates = []
    for root, _, files in os.walk(TEMPLATE_DIR):
        for fname in files:
            if fname.endswith(".json"):
                with open(os.path.join(root, fname)) as f:
                    templates.append(json.load(f))
    return templates

def classify_document(ocr_text: str) -> dict:
    text_lower = ocr_text.lower()
    templates = load_templates()
    
    best_match = None
    best_score = 0
    
    for tmpl in templates:
        score = sum(1 for kw in tmpl["keywords"] if kw.lower() in text_lower)
        if score > best_score:
            best_score = score
            best_match = tmpl
    
    if not best_match or best_score == 0:
        return {"template_id": "unknown", "namespace": "unknown", 
                "template_version": "0", "confidence": 0.0}
    
    confidence = min(best_score / len(best_match["keywords"]), 1.0)
    
    return {
        "template_id": best_match["template_id"],
        "namespace": best_match["namespace"],
        "template_version": best_match["version"],
        "confidence": round(confidence, 2)
    }
```

## SKILL 12: Operator UI - Minimal HTML Structure
```html
<!-- Simple functional operator review page -->
<!-- Fetch /v1/queue → show list → click doc → show fields → edit → POST /v1/correct -->
<input id="file-upload" type="file" accept="image/*,.pdf">
<button onclick="uploadDoc()">Upload & Verify</button>
<div id="result-panel"></div>
<div id="correction-panel" style="display:none">
  <!-- fields rendered dynamically by JS -->
  <button onclick="submitCorrections()">Submit Corrections</button>
</div>
```
