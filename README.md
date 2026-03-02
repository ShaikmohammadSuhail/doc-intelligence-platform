# DocVerify — AI-Powered Document Verification Platform

An end-to-end intelligent document verification system that OCRs, classifies, extracts, validates, and flags Indian government identity documents in seconds.

---

## Features

- **Multi-document support** — Aadhaar, PAN Card, Passport, Voter ID, AP Ration Card, AP Caste Certificate
- **LLM-primary extraction** — Groq Llama-3.3-70B reads noisy OCR text and extracts correct fields even from low-quality images
- **Lightweight image enhancement** — Lanczos 2x upscaling + CLAHE + bilateral denoising + unsharp masking (no heavy ML models)
- **Multi-pass OCR** — EasyOCR on enhanced image; falls back to binarized pass when confidence < 45%
- **PDF & image support** — JPG, PNG, WEBP, PDF (via pypdfium2, no poppler required)
- **Multilingual OCR** — Detects Telugu, Hindi, Tamil, Kannada and auto-translates to English via Groq
- **Tamper detection** — EXIF anomaly, ELA, duplicate hash, blur, hologram and moire checks
- **Stamp & signature detection** — OpenCV-based detection with bounding boxes
- **Operator review queue** — Approve / reject / correct documents with audit log
- **Digital Wallet** — Department-wise storage of verified documents
- **Offline mode** — Queue documents when backend is unreachable; auto-sync on reconnect
- **React dashboard** — Modern UI with real-time confidence scores, field extraction display, and language toggle

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, Uvicorn |
| OCR | EasyOCR (primary), PaddleOCR (optional) |
| LLM | Groq Llama-3.3-70B-Versatile |
| Image processing | OpenCV, Pillow, pypdfium2 |
| Database | Supabase (PostgreSQL) |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS |
| Container | Docker + docker-compose |

---

## Project Structure

```
doc-intel/
├── app/
│   ├── main.py              # FastAPI app + all routes
│   ├── ingest.py            # File upload & storage
│   ├── ocr.py               # EasyOCR with multi-pass enhancement
│   ├── image_enhance.py     # Lightweight image enhancement (no ML)
│   ├── classifier.py        # Rule-based document type classifier
│   ├── extractor.py         # PAN field extraction
│   ├── aadhaar.py           # Aadhaar-specific extraction & validation
│   ├── groq_aadhaar.py      # LLM-primary Aadhaar field extractor
│   ├── passport.py          # Passport extraction & MRZ validation
│   ├── voter_id.py          # Voter ID extraction & validation
│   ├── ration_card.py       # AP Ration Card extraction
│   ├── caste_cert.py        # AP Caste Certificate extraction
│   ├── validator.py         # Field validation rules
│   ├── detector.py          # Stamp/signature/QR detection
│   ├── tamper.py            # Tamper & duplicate detection
│   ├── translator.py        # Multilingual OCR to English translation
│   ├── claude_vision.py     # Groq-powered PAN field extraction
│   ├── llm_assist.py        # LLM verdict for final decision
│   ├── audit.py             # Append-only audit log
│   ├── quality_gate.py      # Upload quality validation
│   ├── address_extractor.py # Address & pincode extraction
│   ├── offline_queue.py     # SQLite offline job queue
│   └── sync.py              # Online/offline sync manager
├── DocVerify Web App Frontend/
│   ├── src/
│   │   ├── pages/           # Dashboard, Queue, Wallet, Analytics
│   │   ├── services/api.ts  # Axios API client
│   │   └── types/index.ts   # TypeScript type definitions
│   └── package.json
├── templates/
│   ├── central/             # PAN, Aadhaar, Passport, Voter ID templates
│   └── state/ap/            # AP Ration Card, Caste Certificate templates
├── data/
│   └── samples/             # Test document images (add your own)
├── ui/                      # Legacy plain HTML operator UI
├── requirements.txt
├── docker-compose.yml
└── Dockerfile
```

---

## Setup

### Prerequisites

- Python 3.11+
- Node.js 18+
- A [Supabase](https://supabase.com) project (free tier works)
- A [Groq](https://console.groq.com) API key (free tier works)

### 1. Clone the repository

```bash
git clone https://github.com/ShaikmohammadSuhail/doc-intel.git
cd doc-intel
```

### 2. Backend setup

```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux / macOS)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure environment

Create a `.env` file in the project root:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
GROQ_API_KEY=your-groq-api-key
UPLOAD_DIR=./data/uploads
SAMPLE_DIR=./data/samples
```

### 4. Create Supabase tables

Run this SQL in your Supabase SQL editor:

```sql
-- Documents table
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

-- Audit log (append-only)
create table audit_logs (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz default now(),
  document_id uuid,
  action text,
  actor text,
  detail jsonb
);

-- Operator corrections / retraining queue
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

### 5. Frontend setup

```bash
cd "DocVerify Web App Frontend"
npm install

# Production build (served automatically by FastAPI at /)
npm run build

# Or run dev server at port 5173
npm run dev
```

### 6. Run the server

```bash
# Windows
venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Linux / macOS
uvicorn app.main:app --reload --port 8000
```

Open [http://localhost:8000](http://localhost:8000)

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/v1/verify` | Upload and verify a document |
| `GET` | `/v1/documents/{doc_id}` | Get document details |
| `GET` | `/v1/queue` | List pending documents for review |
| `POST` | `/v1/correct` | Approve / reject / correct a document |
| `GET` | `/v1/wallet` | Get approved documents (digital wallet) |
| `POST` | `/v1/translate` | Translate document fields to English |
| `GET` | `/v1/health` | System health check |
| `GET` | `/v1/export/{doc_id}` | Export as CSV or JSON |
| `GET` | `/v1/offline/status` | Offline queue status |
| `POST` | `/v1/sync` | Trigger manual sync |

### Example — verify a document

```bash
curl -X POST http://localhost:8000/v1/verify \
  -F "file=@my_aadhaar.jpg" \
  -F "operator_id=op001"
```

---

## Supported Document Types

| Document | Template ID | Key Extracted Fields |
|---|---|---|
| Aadhaar Card | `central::aadhaar_v1` | Name, DOB, Gender, Aadhaar No., Address |
| PAN Card | `central::pan_v1` | Name, Father's Name, DOB, PAN No. |
| Passport | `central::passport_v1` | Name, DOB, Passport No., Nationality, Expiry |
| Voter ID (EPIC) | `central::voter_id_v1` | Name, EPIC No., DOB, Constituency |
| AP Ration Card | `state::AP::ration_card_v1` | Family Head, FBMS ID, Category, Members |
| AP Caste Certificate | `state::AP::caste_cert_v1` | Applicant Name, Caste, Application ID |

---

## How It Works

```
Upload (JPG / PNG / WEBP / PDF)
         |
         v
   Quality Gate -----------> Reject if too blurry / dark / small
         |
         v
   Image Enhancement
   (Lanczos upscale -> CLAHE -> Bilateral filter -> Unsharp mask)
         |
         v
   EasyOCR  (Pass 1: enhanced image)
            (Pass 2: binarized, only when confidence < 45%)
         |
         v
   Language Detection  (Telugu / Hindi / Tamil / Kannada / ...)
         |
         v
   Document Classifier  (keyword scoring -> template_id)
         |
         v
   Field Extraction
   +-----------------------------------------------+
   |  Groq LLM  (PRIMARY)  -> name / dob / gender  |
   |  Regex extractor (FALLBACK) -> fills any gaps  |
   +-----------------------------------------------+
         |
         v
   Field Validation + Tamper Detection + LLM Verdict
         |
         v
   Supabase Insert -> JSON Response to Frontend
```

---

## Docker

```bash
docker-compose up --build
# API at http://localhost:8000
# Swagger docs at http://localhost:8000/docs
```

---

## Aadhaar Notice

Processing Aadhaar numbers is for local/demo use only.
Production use requires UIDAI authorization under the Aadhaar Act 2016.
Aadhaar numbers are auto-masked before storage (XXXX XXXX NNNN).

---

## License

MIT
