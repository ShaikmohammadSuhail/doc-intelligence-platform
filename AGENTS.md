# AGENTS.md — Shared Context for All AI Code Assistants
# Doc Intelligence Platform | Read this before writing ANY code

## WHAT IS BEING BUILT
An AI-powered Document Verification API that:
1. Accepts uploaded Indian government document images (PAN, Passport, Voter ID, AP Ration Card, AP Caste Certificate)
2. Runs OCR to extract text
3. Classifies the document type
4. Extracts and maps fields to a central canonical schema
5. Validates fields, detects stamps/signatures, checks for tampering
6. Lets an operator review and correct via a simple web UI
7. Stores everything in Supabase
8. Logs all actions for audit

## WHO DOES WHAT (Agent Assignments)
| Agent | Assigned Files | DO NOT TOUCH |
|---|---|---|
| Claude Code | main.py, integration, Supabase client, docker-compose | OCR internals |
| Kimi 2.5 | ocr.py (PaddleOCR + EasyOCR ensemble) | FastAPI routes |
| Gemini CLI | ui/index.html (operator review page) | Python backend |
| Codex | detector.py (OpenCV stamp/sig), tamper.py | Supabase operations |

## CRITICAL: DO NOT DO THESE
- Do NOT install Aadhaar or biometric processing logic
- Do NOT use SQLite — use Supabase only
- Do NOT add authentication/JWT — out of scope for hackathon
- Do NOT add frontend frameworks (React, Vue) — plain HTML/JS only
- Do NOT change the function signatures defined in CLAUDE.md
- Do NOT import from a module that doesn't exist yet — use a stub return instead
- Do NOT exceed 80 lines per function

## ENVIRONMENT VARIABLES (all agents must use these)
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-anon-key
UPLOAD_DIR=./data/uploads
SAMPLE_DIR=./data/samples
```
Load with: `from dotenv import load_dotenv; load_dotenv()`

## SUPABASE CLIENT PATTERN (copy exactly)
```python
import os
from supabase import create_client, Client

def get_supabase() -> Client:
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_KEY"]
    return create_client(url, key)
```

## STANDARD RESPONSE FORMAT (all endpoints return this shape)
```json
{
  "doc_id": "uuid-string",
  "status": "success | error | flagged",
  "template_id": "central::pan_v1 | state::AP::ration_card_v1",
  "extracted_fields": {
    "name": {"value": "SHAIK EXAMPLE", "confidence": 0.95},
    "dob": {"value": "1999-01-01", "confidence": 0.91},
    "id_number": {"value": "ABCDE1234F", "confidence": 0.98}
  },
  "mapped_fields": {
    "full_name": "SHAIK EXAMPLE",
    "date_of_birth": "1999-01-01",
    "document_number": "ABCDE1234F"
  },
  "validation": {
    "overall_valid": true,
    "flags": []
  },
  "detection": {
    "stamp_detected": true,
    "signature_detected": true
  },
  "tamper": {
    "is_suspicious": false,
    "flags": []
  },
  "error": null
}
```

## STUB PATTERN (use when real logic not ready)
```python
def my_function(input_data):
    # STUB: replace with real implementation
    return {
        "result": "stub_value",
        "stub": True,
        "error": None
    }
```

## TEMPLATE JSON FORMAT (for templates/ folder)
```json
{
  "template_id": "central::pan_v1",
  "namespace": "central",
  "doc_name": "PAN Card",
  "version": "1",
  "keywords": ["permanent account number", "income tax", "PAN"],
  "fields": {
    "name": {"regex": "[A-Z ]{5,50}", "required": true},
    "father_name": {"regex": "[A-Z ]{5,50}", "required": true},
    "dob": {"regex": "\\d{2}/\\d{2}/\\d{4}", "required": true},
    "pan_number": {"regex": "[A-Z]{5}[0-9]{4}[A-Z]", "required": true}
  },
  "central_mapping": {
    "name": "full_name",
    "dob": "date_of_birth",
    "pan_number": "document_number",
    "father_name": "parent_guardian_name"
  }
}
```

## CURRENT BUILD STATE (update this as you complete modules)
- [ ] F1: ingest.py
- [ ] F2: ocr.py
- [ ] F3: classifier.py
- [ ] F4: extractor.py
- [ ] F5: validator.py
- [ ] F6: detector.py
- [ ] F7: tamper.py
- [ ] F8: ui/index.html
- [ ] F9: audit.py
- [ ] F10: retrain.py
- [ ] main.py integrated
- [ ] Supabase tables created
- [ ] docker-compose working
- [ ] End-to-end test: PAN card PASS
- [ ] End-to-end test: AP Ration Card PASS

## DEPENDENCIES (requirements.txt baseline)
```
fastapi==0.111.0
uvicorn==0.29.0
python-multipart==0.0.9
paddleocr==2.7.3
paddlepaddle-gpu==2.6.1
easyocr==1.7.1
opencv-python==4.9.0.80
Pillow==10.3.0
pdf2image==1.17.0
supabase==2.4.0
python-dotenv==1.0.1
piexif==1.1.3
imagehash==4.3.1
```
