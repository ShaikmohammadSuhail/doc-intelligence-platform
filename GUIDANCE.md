# GUIDANCE.md — Solo Developer Execution Playbook
# Doc Intelligence Platform | Hackathon | March 1–2, 2026
# Submission Deadline: March 2, 12:00 PM IST — NO EXTENSIONS

---

## BEFORE YOU START — ONE-TIME SETUP (Do this RIGHT NOW, ~30 min)

### Step 1: Create Project Folder
```bash
mkdir doc-intel
cd doc-intel
mkdir -p app templates/central templates/state/ap data/uploads data/samples ui
```

### Step 2: Copy the 4 Agent Files
Copy CLAUDE.md, AGENTS.md, SKILLS.md, GUIDANCE.md into the root of doc-intel/

### Step 3: Create .env file
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-anon-key
UPLOAD_DIR=./data/uploads
SAMPLE_DIR=./data/samples
```

### Step 4: Create Supabase Tables
- Go to https://supabase.com → New project
- Open SQL Editor → paste the 3 CREATE TABLE statements from CLAUDE.md → Run

### Step 5: Create requirements.txt
Copy the requirements block from AGENTS.md into requirements.txt

### Step 6: Create virtual environment
```bash
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
```
⚠️ PaddleOCR GPU install may take 10–15 min. Start it and move to next step in parallel.

### Step 7: Get Sample Images (do this while pip installs)
Download these FREE samples (no Aadhaar):
- PAN Card: search "PAN card sample image" on Google Images — use clearly synthetic/specimen ones
- Voter ID: search "EPIC voter ID sample"  
- AP Ration Card: search "AP ration card sample"
Save 2 images per doc type in data/samples/
Label files: pan_sample_1.jpg, pan_sample_2.jpg, voter_sample_1.jpg, ap_ration_1.jpg

---

## PARALLEL EXECUTION PLAN — OPEN 4 TERMINALS

```
Terminal 1 (Kimi 2.5)  → Build ocr.py
Terminal 2 (Claude Code) → Build main.py + integration
Terminal 3 (Gemini CLI) → Build ui/index.html
Terminal 4 (Codex)      → Build detector.py + tamper.py
```

---

## PHASE 1: CORE PIPELINE (Hours 1–5)

### ═══ TERMINAL 1 — Kimi 2.5 — OCR ENGINE ═══

**Prompt to paste into Kimi 2.5:**
```
Read AGENTS.md and SKILLS.md first.
Build app/ocr.py for the doc-intel project.

Requirements:
- Use SKILL 2 (PaddleOCR), SKILL 3 (EasyOCR), SKILL 4 (ensemble) from SKILLS.md exactly
- Add run_ocr(file_path, file_type) as the main exported function
- If file_type is "pdf", convert first page to image using SKILL 5 from SKILLS.md, then run OCR
- PaddleOCR is primary, EasyOCR is fallback if confidence < 0.75
- Follow the API contract in CLAUDE.md for F2
- Add if __name__ == "__main__": block that tests with ./data/samples/pan_sample_1.jpg
- Keep each function under 80 lines
- Return error key in dict on exception, never raise
```

**After Kimi writes ocr.py — MANUAL CHECK:**
```bash
cd doc-intel
python app/ocr.py
```
✅ Expected: prints a dict with "text", "confidence", "engine_used"
❌ If GPU error: add use_gpu=False in PaddleOCR init temporarily

---

### ═══ TERMINAL 2 — Claude Code — INGEST + MAIN ═══

**Start Claude Code:**
```bash
cd doc-intel
claude  # starts Claude Code in this directory
```

**First prompt to Claude Code:**
```
Read CLAUDE.md, AGENTS.md, and SKILLS.md.

Task 1: Create app/ingest.py using SKILL 10 from SKILLS.md exactly.
Task 2: Create app/main.py with FastAPI app, CORS middleware, and ONE route: POST /v1/verify
        - For now, /v1/verify should only call ingest_document() and return the result
        - Import from ingest.py
        - Follow SKILL 1 from SKILLS.md for the FastAPI setup
Task 3: Create a minimal requirements.txt if it doesn't exist
Task 4: Run the app with: uvicorn app.main:app --reload --port 8000
Task 5: Test it with: curl -X POST http://localhost:8000/v1/verify -F "file=@data/samples/pan_sample_1.jpg"
```

**MANUAL CHECK after ingest works:**
- Open browser: http://localhost:8000/docs
- You should see the Swagger UI with /v1/verify endpoint
- Upload pan_sample_1.jpg via Swagger UI
- ✅ Expected: returns {"doc_id": "uuid...", "file_path": "...", "file_type": "image"}

---

### ═══ TERMINAL 3 — Gemini CLI — OPERATOR UI ═══

**Prompt to paste into Gemini CLI:**
```
Read AGENTS.md and SKILL 12 from SKILLS.md.

Build ui/index.html — a plain HTML + vanilla JavaScript operator review page.
No CSS frameworks. No React. Keep it simple and functional.

The page must have:
1. File upload input + "Upload & Verify" button
   → POST to http://localhost:8000/v1/verify with multipart form
   → Show the returned JSON response nicely formatted

2. A "Pending Queue" section with a "Load Queue" button
   → GET http://localhost:8000/v1/queue
   → Show list of documents with doc_id, status, template_id

3. When a document is clicked from the queue:
   → Show the extracted fields as editable input boxes
   → Each field shows: field name, current value (editable), confidence score
   → "Submit Corrections" button → POST http://localhost:8000/v1/correct with:
     {doc_id, corrections: [{field_name, corrected_value}], operator_id: "op1"}

4. Show a simple status message after each action (success/error)

No styling needed — just working functional HTML with inline JS.
Use fetch() for all API calls.
```

**MANUAL CHECK:**
- Open ui/index.html in browser (directly, file://)
- Upload a sample image
- ✅ Expected: shows JSON response with extracted fields

---

### ═══ TERMINAL 4 — Codex — DETECTION + TAMPER ═══

**Prompt to paste into Codex:**
```
Read AGENTS.md and SKILLS.md.

Task 1: Build app/detector.py using SKILL 8 (OpenCV stamp/sig detection) from SKILLS.md exactly.
        - Export detect_stamps_and_signatures(file_path: str) -> dict
        - Follow F6 API contract from CLAUDE.md
        - Add __main__ test block with data/samples/pan_sample_1.jpg

Task 2: Build app/tamper.py using SKILL 9 (tamper heuristics) from SKILLS.md exactly.
        - Export check_tamper(file_path: str, doc_id: str) -> dict
        - Follow F7 API contract from CLAUDE.md
        - Add __main__ test block

Do NOT use Supabase in these files. No network calls.
Keep each function under 80 lines.
Return error key in dict on any exception.
```

**MANUAL CHECK:**
```bash
python app/detector.py
python app/tamper.py
```
✅ Expected: both print dicts with detection results

---

## PHASE 2: CLASSIFICATION + EXTRACTION (Hours 3–6)

### After Phase 1 modules pass their manual checks → go to Claude Code (Terminal 2)

**Prompt to Claude Code:**
```
Phase 1 is done. Now:

Task 1: Build app/classifier.py using SKILL 11 from SKILLS.md.
        - Load templates from templates/ folder
        - Return template_id, namespace, confidence
        - Follow F3 contract in CLAUDE.md

Task 2: Build templates/central/pan.json using the TEMPLATE JSON FORMAT from AGENTS.md
        Keywords for PAN: ["permanent account number", "income tax department", "pan", "govt of india"]
        Fields: name, father_name, dob, pan_number

Task 3: Build templates/state/ap/ration_card.json
        Keywords: ["ration card", "andhra pradesh", "civil supplies", "family"]
        Fields: card_number, head_of_family, category, address

Task 4: Build app/extractor.py
        - Input: ocr_text, template_id
        - Load the matching template JSON
        - Use regex patterns from template fields to extract values
        - Map extracted fields to central_mapping keys
        - Return extracted_fields dict and mapped_fields dict
        - Follow F4 contract in CLAUDE.md

Test classifier with: python app/classifier.py (add __main__ block with sample PAN text)
```

---

## PHASE 3: VALIDATION + INTEGRATION (Hours 5–8)

**Prompt to Claude Code (Terminal 2):**
```
Task 1: Build app/validator.py
        - Input: mapped_fields dict, template_id
        - Run regex validation on each field using template rules
        - Check required fields are present and not empty
        - Return validation_results per field + overall_valid + flags list
        - Follow F5 contract in CLAUDE.md

Task 2: Build app/audit.py using SKILL 7 from SKILLS.md
        - Export log_audit(document_id, action, actor, detail) function
        - Uses Supabase to insert into audit_logs table

Task 3: Build app/retrain.py
        - Export push_to_retrain_queue(doc_id, field_name, original, corrected, operator_id)
        - Inserts into retrain_queue Supabase table

Task 4: NOW INTEGRATE everything into /v1/verify in main.py:
        Import: ingest, ocr, classifier, extractor, validator, detector, tamper, audit
        Pipeline order:
        1. ingest_document(file) → get doc_id, file_path
        2. run_ocr(file_path, file_type) → get ocr result
        3. classify_document(ocr_text) → get template_id
        4. extract_and_map(ocr_text, template_id) → get fields
        5. validate_fields(mapped_fields, template_id) → get validation
        6. detect_stamps_and_signatures(file_path) → get detection
        7. check_tamper(file_path, doc_id) → get tamper flags
        8. Insert full result into Supabase documents table
        9. log_audit(doc_id, "verify", operator_id, {template_id})
        10. Return full response JSON (see AGENTS.md STANDARD RESPONSE FORMAT)

        Also add:
        - GET /v1/documents/{doc_id} → fetch from Supabase
        - POST /v1/correct → save to retrain_queue + update document status
        - GET /v1/queue → fetch documents where status="pending"
```

---

## PHASE 4: END-TO-END TESTING (Hours 8–10)

### Manual Checks — Do ALL of these yourself

**Test 1: Full pipeline with PAN card**
```bash
curl -X POST http://localhost:8000/v1/verify \
  -F "file=@data/samples/pan_sample_1.jpg" \
  -F "operator_id=shaik"
```
✅ Check: template_id = "central::pan_v1", pan_number extracted, confidence > 0.7

**Test 2: AP Ration Card**
```bash
curl -X POST http://localhost:8000/v1/verify \
  -F "file=@data/samples/ap_ration_1.jpg" \
  -F "operator_id=shaik"
```
✅ Check: template_id = "state::AP::ration_card_v1", fields extracted

**Test 3: Get document by ID**
```bash
curl http://localhost:8000/v1/documents/{doc_id_from_test_1}
```
✅ Check: full document record returned from Supabase

**Test 4: Submit correction via UI**
- Open ui/index.html
- Load Queue → click a document
- Edit a field → Submit Corrections
- ✅ Check: Supabase retrain_queue table has new row

**Test 5: Check audit logs**
- Go to Supabase dashboard → Table Editor → audit_logs
- ✅ Check: rows exist for each verify action

**Test 6: Duplicate detection**
```bash
# Upload same image twice
curl -X POST http://localhost:8000/v1/verify -F "file=@data/samples/pan_sample_1.jpg"
curl -X POST http://localhost:8000/v1/verify -F "file=@data/samples/pan_sample_1.jpg"
```
✅ Check: second response has tamper.is_duplicate = true

---

## PHASE 5: PACKAGING + SUBMISSION (Hours 10–13)

### Prompt to Claude Code (Terminal 2):
```
Create docker-compose.yml for the project:
- Service: api → builds from Dockerfile → runs uvicorn app.main:app --host 0.0.0.0 --port 8000
- Mount: ./data as /app/data volume
- Env: reads from .env file
- Expose port 8000

Create Dockerfile:
- FROM python:3.11-slim
- Install poppler-utils (for pdf2image)
- pip install -r requirements.txt
- CMD uvicorn app.main:app --host 0.0.0.0 --port 8000

Create README.md with:
1. Project description (2 sentences)
2. Quick start: git clone → cp .env.example .env → docker-compose up
3. API endpoints list with example curl commands
4. Sample dataset used and where to get test images
5. Known limitations and what's stubbed
6. 2-minute demo script (what to click and show)
```

### Final Manual Checks Before Submission:
```bash
docker-compose up --build
# In another terminal:
curl -X POST http://localhost:8000/v1/verify -F "file=@data/samples/pan_sample_1.jpg"
```
✅ Works in Docker → You're ready to submit

---

## WHAT TO SUBMIT
1. GitHub repo link (push everything except .env)
2. README.md (auto-included in repo)  
3. Screenshot of: Supabase tables with data + API response JSON + Operator UI
4. Screen recording: 2 min showing upload → verify → operator correction flow

---

## IF THINGS BREAK — QUICK FIXES

| Problem | Fix |
|---|---|
| PaddleOCR GPU error | Set use_gpu=False in ocr.py |
| pdf2image fails | Install poppler: `choco install poppler` or use winget |
| Supabase connection error | Check .env SUPABASE_URL and KEY, no trailing slash |
| EasyOCR first run slow | It downloads models on first run — wait 5 min |
| Docker build fails | Try running without Docker first: `uvicorn app.main:app --reload` |
| Field extraction empty | Print raw OCR text and check if keywords match template |
| Classification returns unknown | Add more keywords to template JSON |

---

## TIME CHECKPOINTS

| Time | What should be done |
|---|---|
| +2h from now | ingest.py + ocr.py working, basic /v1/verify returns OCR text |
| +5h | Full pipeline working for PAN card (all 7 functions integrated) |
| +8h | AP Ration Card also working, operator UI functional |
| +10h | All manual tests passing, Supabase has real data |
| +12h | Docker working, README done |
| +13h | Submitted ✅ |
| Buffer | 11h before deadline — use for bug fixes or sleep |
