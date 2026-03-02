# CLAUDE.md — Claude Code Agent Instructions
# Doc Intelligence Platform | Hackathon Build | Solo Developer

## PROJECT CONTEXT
Building an AI-powered Document Verification Platform.
Core flow: Upload doc image/PDF → OCR → Classify doc type → Extract fields → Map to central schema → Validate → Flag tamper/stamp → Operator review → Store results.

## YOUR ROLE (Claude Code)
You are the INTEGRATION agent.
- Wire functions together in main.py and FastAPI routes
- Ensure all modules talk to each other correctly
- Write the Supabase client setup and DB operations
- Run tests after each integration step
- DO NOT rewrite what other modules already do — import and use them

## TECH STACK (DO NOT CHANGE)
- Language: Python 3.11
- Framework: FastAPI + Uvicorn
- OCR: PaddleOCR (primary), EasyOCR (fallback)
- DB: Supabase (supabase-py client) — see SKILLS.md for pattern
- Image processing: OpenCV (cv2), Pillow
- PDF handling: pdf2image + poppler
- Container: Docker + docker-compose
- OS: Windows 11

## PROJECT STRUCTURE
```
doc-intel/
├── app/
│   ├── main.py          ← FastAPI app entry + route registration
│   ├── ingest.py        ← F1: file upload, save to disk, return doc_id
│   ├── ocr.py           ← F2: PaddleOCR + EasyOCR ensemble
│   ├── classifier.py    ← F3: rule-based doc type classifier
│   ├── extractor.py     ← F4: field extraction + mapping to central schema
│   ├── validator.py     ← F5: per-field confidence + validation rules
│   ├── detector.py      ← F6: stamp/signature detection via OpenCV
│   ├── tamper.py        ← F7: EXIF checks + hash duplicate detection
│   ├── audit.py         ← F9: append-only audit log to Supabase
│   └── retrain.py       ← F10: push operator corrections to retrain_queue table
├── templates/
│   ├── central/
│   │   ├── pan.json
│   │   ├── passport.json
│   │   └── voter_id.json
│   └── state/
│       └── ap/
│           ├── ration_card.json
│           └── caste_certificate.json
├── ui/
│   └── index.html       ← Operator UI (plain HTML/JS, no framework)
├── data/samples/        ← Test images go here
├── .env                 ← Supabase URL + KEY (never commit)
├── requirements.txt
├── docker-compose.yml
└── README.md
```

## SUPABASE TABLES (create these in Supabase dashboard first)
```sql
-- documents: main record per uploaded doc
create table documents (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz default now(),
  filename text,
  file_path text,
  doc_type text,
  template_id text,
  raw_ocr jsonb,
  extracted_fields jsonb,
  mapped_fields jsonb,
  confidence_scores jsonb,
  validation_flags jsonb,
  tamper_flags jsonb,
  stamp_detected boolean,
  status text default 'pending'
);

-- audit_logs: append-only, never update or delete
create table audit_logs (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz default now(),
  document_id uuid,
  action text,
  actor text,
  detail jsonb
);

-- retrain_queue: operator corrections
create table retrain_queue (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz default now(),
  document_id uuid,
  field_name text,
  original_value text,
  corrected_value text,
  operator_id text
);
```

## CODING RULES (STRICT)
1. Each function file is self-contained — it exports ONE main function
2. All functions return a dict (never raise unhandled exceptions — catch and return error key)
3. Use async def for all FastAPI route handlers
4. Never hardcode Supabase URL/KEY — always read from os.environ
5. Max 80 lines per function — split if longer
6. Add a # STUB comment if a feature is mocked/incomplete
7. Every file must have a if __name__ == "__main__": test block at the bottom

## API CONTRACTS (what each function expects and returns)

### F1 ingest.py
```python
# Input: UploadFile (FastAPI)
# Output: {"doc_id": str, "file_path": str, "file_type": "image"|"pdf", "error": None}
async def ingest_document(file: UploadFile) -> dict
```

### F2 ocr.py
```python
# Input: file_path: str, file_type: str
# Output: {"text": str, "tokens": list[dict], "engine_used": str, "confidence": float, "error": None}
def run_ocr(file_path: str, file_type: str) -> dict
```

### F3 classifier.py
```python
# Input: ocr_text: str
# Output: {"template_id": str, "namespace": "central"|"state::AP", "template_version": str, "confidence": float}
def classify_document(ocr_text: str) -> dict
```

### F4 extractor.py
```python
# Input: ocr_text: str, template_id: str
# Output: {"fields": dict, "mapped_fields": dict, "source_template": str}
def extract_and_map(ocr_text: str, template_id: str) -> dict
```

### F5 validator.py
```python
# Input: mapped_fields: dict, template_id: str
# Output: {"validation_results": dict, "overall_valid": bool, "flags": list}
def validate_fields(mapped_fields: dict, template_id: str) -> dict
```

### F6 detector.py
```python
# Input: file_path: str
# Output: {"stamp_detected": bool, "stamp_bbox": list, "signature_detected": bool, "sig_bbox": list}
def detect_stamps_and_signatures(file_path: str) -> dict
```

### F7 tamper.py
```python
# Input: file_path: str, doc_id: str
# Output: {"is_suspicious": bool, "flags": list[str], "exif_anomaly": bool, "is_duplicate": bool}
def check_tamper(file_path: str, doc_id: str) -> dict
```

## MAIN API ENDPOINT TO BUILD
```
POST /v1/verify
  - accepts: multipart/form-data with file + operator_id
  - calls: ingest → ocr → classify → extract → validate → detect → tamper → audit
  - returns: full JSON response (see SKILLS.md for response schema)

GET /v1/documents/{doc_id}
  - returns stored document record from Supabase

POST /v1/correct
  - accepts: {doc_id, field_name, corrected_value, operator_id}
  - saves to retrain_queue + updates document status to "corrected"
  - logs to audit

GET /v1/queue
  - returns list of documents with status "pending" for operator review
```

## INTEGRATION ORDER
1. Set up Supabase client (use SKILLS.md pattern)
2. Build /v1/verify route calling F1 (ingest) only first — test it
3. Add F2 (OCR) to the route — test with a real image
4. Add F3 (classify) — test
5. Add F4 (extract+map) — test
6. Add F5 (validate) — test
7. Add F6+F7 (detect+tamper) — test
8. Add audit logging (F9) after each step
9. Add /v1/correct and /v1/queue routes
10. Final end-to-end test with PAN card sample + AP Ration Card sample
