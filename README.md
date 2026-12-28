# CG e-Procurement Chatbot

An AI-powered Retrieval-Augmented Generation (RAG) assistant for the **Chhattisgarh e-Procurement Portal**. It helps **Vendors/Contractors** and **Government Officers** query portal user manuals, Chhattisgarh Store Purchase Rules, General Financial Rules (GFR 2017 / updated 2026), CVC compliance guidelines, and GeM procurement rules in **English, Hindi (Devanagari), and Hinglish (Roman script)**.

---

## 🚀 Key Features

* **Hybrid Cloud + Local LLM Architecture:**
  * Primary reasoning LLM powered by **Sarvam API (`sarvam-105b-conversations`)** for grounded, dialogue-optimized responses with reasoning-content extraction and zero CoT leakage.
  * Automatic fallback to a local fine-tuned Ollama model (**`cg-procurement-chatbot`** via `Modelfile`) if the Sarvam API is disabled or unreachable.
* **Role-Based & Unified Knowledge Bases:**
  * Supports `vendor` (`bidder`, `supplier`), `government_officer` (`govt`, `government`, `department`, `officer`), and `unified` (default) session modes.
  * Separate document stores and **Qdrant** vector collections for Vendor Manuals (`backend/data/vendor_manuals`) and Government Rules (`backend/data/govt_rules`).
* **Smart Domain Routing & Retrieval (`DomainCentroidRouter`):**
  * Classifies queries across three procurement domains (`PORTAL_OPERATIONS`, `CG_STATE_RULES`, `CENTRAL_GFR_RULES`) with fuzzy typo handling, Hindi/Hinglish keyword support, and preferred-source routing.
  * Performs rule-number extraction and filtering (e.g., GFR Rules 149, 170, 171; CG Store Purchase Rules 4.3.2, 4.3.3), topic boosting, and domain terminology glossary injection (`EMD`, `PBG/SD`, `DSC`, `GFR`, `GeM`, `NIT`, `BOQ`, `CRN`, `TIA`, `L1`).
* **3-Tier Multilingual Pipeline (English / Hindi / Hinglish):**
  * Auto-detects language (respecting explicit instructions like *"in English"*, *"in Hindi"*, or *"in Hinglish"*).
  * Normalizes colloquial Hinglish slang and translates Hindi/Hinglish queries to English for retrieval using:
    1. **Tier 1:** Sarvam Neural Machine Translation API (`mayura:v1`) with domain keyword preservation (`corrigendum`, `EMD`, `DSC`).
    2. **Tier 2:** Google Translate (`deep_translator`).
    3. **Tier 3:** Local Ollama fallback model (`sarvam-cpu`).
  * Responses are generated in the user's detected language with post-processing cleanup.
* **SSE Streaming with Keepalive & Context Handling:**
  * Streams responses over Server-Sent Events (`POST /api/v1/chat`) with periodic `: keepalive` heartbeats (every 2.5s), answer preamble trimming, and a final `replace` cleanup event.
  * Response footer shows a minimal lightning icon (`⚡`) for Sarvam cloud responses (or `*💻 Model: Local Ollama Fallback*` when served locally).
* **Conversational Memory & Coreference Resolution:**
  * Uses recent conversation history (last 5 turns loaded, last 3 injected into prompt) to contextualize short or vague follow-up queries (including GeM catalog follow-ups) before retrieval.
* **GeM Catalog Budget Suite & Financial Sanction Notes:**
  * SQLite-backed **GeM product catalog** (`backend/data/gem_catalog.db`) with universal word-boundary category matching and live **Playwright** scraping fallback.
  * Embedded **APScheduler** job refreshes GeM catalog data nightly at 2:00 AM.
  * Evaluates budget/threshold queries with comparative L1/L2/L3 matrices and generates downloadable **Financial Sanction Note PDFs** (`/api/v1/download-sanction-pdf/{filename}`).
* **Interactive Chat Widget & PDF Viewer:**
  * Every answer cites source documents and page references (e.g., `[Page 42]`). Clicking a citation opens the cited PDF directly in the built-in **PDF.js** viewer.
  * Includes **Text-to-Speech (TTS)** (via `/api/v1/tts` using `gTTS` for Hindi/English), **Copy to Clipboard**, markdown table rendering, sanction PDF download buttons, click-outside auto-minimize, and an AI reference disclaimer footnote.
  * Auto-detects Nginx reverse-proxy subpath prefixes (such as `/procurementbot`) in `frontend/chat-widget.html`.
* **Feedback, Dynamic Learning & Admin Analytics:**
  * Records thumbs-up/down feedback (`POST /api/v1/chat/feedback`); liked Q&As can be ingested back into the vector store for continuous improvement.
  * Admin endpoints for analytics, runtime config, active sessions, indexed document listing, and PDF analytics report export.

---

## 🛠️ Architecture

| Layer | Technology |
|---|---|
| **Backend API** | FastAPI (Python 3.11) + Uvicorn (default port `8001`) |
| **Frontend** | Standalone `frontend/chat-widget.html` + React 18 / Webpack 5 chat widget (`frontend/src/`) |
| **Vector Store** | Qdrant (`vendor_manuals` & `govt_rules` collections under `backend/db/`) |
| **Primary LLM** | Sarvam API (`sarvam-105b-conversations`) |
| **Fallback LLM** | Local fine-tuned GGUF model via Ollama (`cg-procurement-chatbot`, built from `Modelfile`) |
| **Translation** | Sarvam Neural Translation (`mayura:v1`) → Google Translate → Ollama (`sarvam-cpu`) |
| **Embeddings** | `bge-m3` via Ollama (`/api/embed` batching with local JSON caching) |
| **GeM Catalog & Jobs** | SQLite (`backend/data/gem_catalog.db`), Playwright, APScheduler |
| **Document / PDF / OCR** | PyPDF2, pdfplumber, PyMuPDF (`fitz`), EasyOCR / Tesseract (`hi`, `en`), optional LlamaParse |
| **TTS** | Google TTS (`gTTS`) via `GET /api/v1/tts` |
| **CI/CD** | GitHub Actions self-hosted runner (`.github/workflows/deploy.yml`) auto-syncs `sarvam-api` and `main` |

---

## ⚙️ Project Setup

### 1. Prerequisites
Ensure you have the following installed:
* **Python 3.11**
* **Node.js (v18+)** (only needed if rebuilding the React/Webpack widget)
* **Ollama** (for `bge-m3` embeddings, local fallback LLM, and Tier 3 translation)

### 2. Ollama Models
Pull the required embedding model (and optional local fallback/translation models):
```bash
ollama pull bge-m3
# Optional local translation fallback:
ollama pull mashriram/sarvam-1:latest
# Optional: create local fine-tuned fallback LLM from Modelfile + GGUF
ollama create cg-procurement-chatbot -f Modelfile
```

### 3. Environment Variables
Configure these environment variables as needed (defaults are in [config.py](backend/app/core/config.py)):

| Variable | Description | Default |
|---|---|---|
| `SARVAM_ENABLED` | Enable/disable Sarvam cloud API | `true` |
| `SARVAM_API_KEY` | Sarvam API subscription key | — |
| `SARVAM_API_URL` | Sarvam chat completions endpoint | `https://api.sarvam.ai/v1/chat/completions` |
| `SARVAM_MODEL` | Primary Sarvam LLM model | `sarvam-105b-conversations` |
| `SARVAM_CONNECT_TIMEOUT` | Sarvam connect timeout (seconds) | `10.0` |
| `SARVAM_READ_TIMEOUT` | Sarvam read timeout (seconds) | `60.0` |
| `OLLAMA_URL` | Ollama server URL | `http://localhost:11434` |
| `LLM_MODEL` / `FALLBACK_LLM_MODEL` | Local fallback Ollama model name | `cg-procurement-chatbot` |
| `TRANSLATION_MODEL` | Local Tier 3 translation model | `sarvam-cpu` |
| `QDRANT_URL` | Optional remote Qdrant server URL (uses local disk if unset) | `None` |
| `LLAMA_CLOUD_API_KEY` | Optional LlamaParse key for Hindi/Kruti Dev PDF extraction | — |

### 4. Backend Setup
1. From the repository root, create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
2. Install Python dependencies (including `qdrant-client`, `gtts`, `pymupdf`, `deep-translator`, `requests`, and `langchain-ollama`/`langchain-core` if not already installed):
   ```bash
   pip install -r requirements.txt
   ```
3. Ingest documents from `backend/data/vendor_manuals` and `backend/data/govt_rules` into Qdrant:
   ```bash
   venv\Scripts\python.exe scripts/ingest_documents.py
   # Or use the helper batch script on Windows:
   run_ingestion.bat
   ```
   For adding individual updated files without full re-ingestion, see `scripts/ingest_incremental.py`.
4. Start the FastAPI backend server (runs on port `8001`):
   ```bash
   cd backend
   ..\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
   # Or on Windows:
   run_backend.bat
   ```

### 5. Frontend Setup
The standalone chat widget is served directly by FastAPI at:
```text
http://localhost:8001/static/chat-widget.html
```
(Or launch it on Windows with `run_frontend.bat`.)

If modifying the React/Webpack widget (`frontend/src/`):
```bash
cd frontend
npm install
npm run dev      # development watch build
npm run build    # production bundle (dist/widget.js)
```

---

## 🔌 Key API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | API info and endpoint overview |
| `GET` | `/health` | System & RAG engine health check |
| `POST` | `/api/v1/start` | Start a session (`vendor`, `government_officer`, or `unified`) |
| `POST` | `/api/v1/chat` | SSE streaming RAG chat endpoint |
| `POST` | `/api/v1/chat/feedback` | Submit satisfaction feedback & trigger dynamic learning |
| `GET` | `/api/v1/tts` | Text-to-Speech audio stream (`lang=hi` or `en`) |
| `GET` | `/api/v1/download-sanction-pdf/{filename}` | Download generated GeM Financial Sanction Note PDF |
| `GET` | `/api/v1/stats` | Vector store & system statistics |
| `GET` | `/api/v1/admin/analytics` | Usage and satisfaction metrics |
| `GET` / `POST` | `/api/v1/admin/config` | Read/update runtime prompt & translation config |
| `GET` / `DELETE` | `/api/v1/admin/sessions` | Inspect or delete active chat sessions |
| `GET` | `/api/v1/admin/documents` | List indexed knowledge base documents |
| `GET` | `/api/v1/admin/export_pdf` | Export analytics report as PDF |

Static mounts:
* `/static` → `frontend/`
* `/docs/govt` → `backend/data/govt_rules/`
* `/docs/vendor` → `backend/data/vendor_manuals/`

---

## 📊 Evaluation & Testing

Automated test and benchmark scripts live in `scripts/`:

* **Rigorous 17-Test Diagnostic Battery:** Tests retrieval routing, multi-turn context isolation, Hindi/Hinglish/English/typo handling, reasoning leakage, role segregation, and guardrails (against the running backend on port `8001`).
  ```bash
  python scripts/run_rigorous_tests.py
  ```
* **Robust Test Suite:** End-to-end automated checks across procurement scenarios.
  ```bash
  python scripts/run_robust_test_suite.py
  ```
* **Dual Model Evaluation (Local Ollama vs Sarvam API):** Compares latency and response quality across 50 Store & Purchase Rules scenario queries (reports saved under `scripts/dual_evaluation_report.*`).
  ```bash
  python scripts/run_dual_evaluation.py
  ```
