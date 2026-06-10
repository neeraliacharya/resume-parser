# Resume Parser

An LLM-powered resume parsing service that accepts a PDF or DOCX file and returns fully structured JSON — contact details, work history, education, skills, certifications, awards, projects, publications, languages, and more.

Built with **FastAPI · SQLite · Groq (Llama 3.3 70B) · Streamlit**.

---

## What It Does

1. **User** uploads a PDF or DOCX resume via the Streamlit UI or a direct `POST /api/upload` call
2. The API validates the file type and size, saves the raw file to disk, and assigns a UUID `document_id`
3. PyMuPDF / python-docx extracts plain text from the file
4. A regex pre-pass finds every URL in the document and injects the guaranteed list into the prompt
5. The text is sent to the configured LLM with the full `ResumeData` JSON schema embedded in the prompt
6. If the LLM returns malformed JSON the service retries **once** with a self-repair prompt before failing
7. The validated result is stored in SQLite and returned immediately — no polling required
8. **User** can retrieve any previous result at any time via `GET /api/resume/{document_id}`

---

## What Gets Extracted

Every field is optional — a resume missing any section still parses successfully.

| Section | Fields |
|---|---|
| **Contact** | name, email, phone, location, LinkedIn, GitHub, website, blog, Twitter/X, other links |
| **Summary** | professional / objective statement |
| **Work Experience** | company, role, **project name**, location, dates, duration, responsibilities, achievements, technologies |
| **Education** | institution, degree, field, year, GPA, honours, activities |
| **Skills** | full flat list — scanned from every section of the document |
| **Certifications** | name, issuer, year, expiry, credential ID, verification URL |
| **Awards** | title, issuer, year, description |
| **Projects** | name, description, URL, dates, technologies, highlights |
| **Publications** | title, publisher, year, URL, description |
| **Languages** | language + proficiency level |
| **Volunteer Work** | organisation, role, dates, description |
| **Interests** | hobbies and personal interests |
| **References** | reference lines or "available on request" |

---

## Extraction Quality

Three prompt-engineering techniques ensure accurate, complete output:

### 1. URL pre-extraction (regex → guaranteed list)
Before the LLM runs, a regex pass finds every URL in the raw text (`https://…`, bare `linkedin.com/in/…`, `www.x.y/path`, URLs inside parentheses). The complete list is injected into the prompt verbatim:

```
GUARANTEED URLS — assign each to the correct field; unrecognised ones go in contact.other_links:
  - linkedin.com/in/janesmith
  - https://github.com/janesmith
  - https://medium.com/@janesmith
```

The LLM only has to *categorise* URLs, not discover them — so none can be silently missed.

### 2. Anti-hallucination rules
The prompt explicitly guards against invented entries:

- A `work_experience` entry requires its own job title **and** its own date range to exist in the text — no splitting one role into two, no inventing roles
- A `projects` entry must be explicitly listed — nothing is inferred
- "Count the distinct entries before writing JSON and make the counts match exactly"

### 3. Exhaustive skills extraction
The prompt instructs the LLM to scan *every* section — skills block, job bullets, project descriptions, certifications, education — and emit each skill as its own array element with no cap. The UI renders skills in batches of 20 chips per `st.markdown` call so Streamlit never silently truncates a long list.

---

## Tech Stack

| Concern | Choice |
|---|---|
| HTTP framework | FastAPI 0.104.1 |
| ASGI server | Uvicorn 0.24.0 |
| UI | Streamlit 1.28.0 |
| PDF extraction | PyMuPDF 1.23.8 |
| DOCX extraction | python-docx 1.1.0 |
| Data validation | Pydantic v2 (2.5.0) |
| Configuration | pydantic-settings 2.1.0 |
| LLM (default) | Groq — Llama 3.3 70B via OpenAI-compatible API |
| LLM (alternate) | Gemini 2.0 Flash · OpenAI · Anthropic Claude · Ollama (local) |
| HTTP client (UI→API) | httpx 0.25.2 |
| Database | SQLite (stdlib `sqlite3`, WAL mode) |
| Logging | loguru 0.7.2 |
| Testing | pytest 7.4.3 |

---

## Prerequisites

- **Python 3.11 or 3.12** — `pymupdf==1.23.8` has no pre-built wheel for Python 3.13+; installing on 3.13+ will fail
- A free **Groq API key** from [console.groq.com](https://console.groq.com) (default provider)
- Optionally a **Gemini API key** from [aistudio.google.com](https://aistudio.google.com) as a fallback

---

## Setup

### 1. Clone and enter the repo

```bash
git clone <repo-url>
cd resume-parser
```

### 2. Create a Python 3.11 virtual environment

```bash
python3.11 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

Development tools (pytest, ruff, mypy):

```bash
pip install -r requirements-dev.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your API key for the chosen provider (Groq by default):

```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
```

All other defaults work out of the box.

---

## LLM Provider Options

Switch providers by changing a single line in `.env` — no code changes required.

### Option A — Groq (default, free tier, fastest)

```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
GROQ_MODEL=llama-3.3-70b-versatile
```

Get a free key at [console.groq.com](https://console.groq.com).

### Option B — Gemini (Google, free tier)

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIza...
GEMINI_MODEL=gemini-2.0-flash
```

Get a free key at [aistudio.google.com](https://aistudio.google.com).

### Option C — Ollama (fully local, no key needed)

```bash
ollama pull llama2       # or mistral, llama3, etc.
ollama serve
```

```env
LLM_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=llama2
```

### Option D — OpenAI

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

### Option E — Anthropic

```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-3-haiku-20240307
```

---

## Running

### Start the API

```bash
uvicorn app.main:app --reload
```

API available at [http://localhost:8000](http://localhost:8000).
Interactive Swagger docs at [http://localhost:8000/docs](http://localhost:8000/docs).

Confirm the right provider is active — you should see this line in the startup log:

```
Resume Parser API started | provider=groq db=data/resumes.db
```

### Start the UI (separate terminal)

```bash
streamlit run ui/streamlit_app.py
```

UI available at [http://localhost:8501](http://localhost:8501).

To point the UI at a non-default API host:

```bash
API_BASE_URL=http://my-server:8000 streamlit run ui/streamlit_app.py
```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `groq` | Active backend: `groq` \| `gemini` \| `openai` \| `anthropic` \| `ollama` |
| `GROQ_API_KEY` | — | Groq API key (required when `LLM_PROVIDER=groq`) |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model name |
| `GEMINI_API_KEY` | — | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model name |
| `OPENAI_API_KEY` | — | OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `ANTHROPIC_API_KEY` | — | Anthropic API key |
| `ANTHROPIC_MODEL` | `claude-3-haiku-20240307` | Anthropic model name |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server base URL |
| `OLLAMA_MODEL` | `llama2` | Ollama model name |
| `UPLOAD_DIR` | `data/uploads` | Directory for raw uploaded files |
| `DB_PATH` | `data/resumes.db` | SQLite database path |
| `MAX_FILE_SIZE_MB` | `10` | Maximum upload size in MB |

---

## Sample API Calls

### Upload a resume

```bash
curl -X POST http://localhost:8000/api/upload \
  -F "file=@/path/to/resume.pdf" | python -m json.tool
```

Example response:

```json
{
  "document_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "filename": "resume.pdf",
  "status": "completed",
  "data": {
    "contact": {
      "name": "Jane Smith",
      "email": "jane@example.com",
      "phone": "+1-555-0100",
      "location": "San Francisco, CA",
      "linkedin": "https://linkedin.com/in/janesmith",
      "github": "https://github.com/janesmith",
      "website": "https://janesmith.dev",
      "blog": "https://medium.com/@janesmith",
      "twitter": null,
      "other_links": ["https://kaggle.com/janesmith"]
    },
    "summary": "Senior software engineer with 8 years of experience...",
    "work_experience": [
      {
        "company": "Acme Corp",
        "role": "Senior Engineer",
        "project_name": "RAG Semantic Search Platform",
        "location": "San Francisco, CA",
        "start_date": "2020-03",
        "end_date": "Present",
        "responsibilities": ["Led migration of monolith to microservices"],
        "achievements": ["Reduced API latency by 40%"],
        "technologies": ["Python", "Kubernetes", "Postgres"]
      }
    ],
    "skills": ["Python", "FastAPI", "Docker", "PostgreSQL", "Redis", "LangChain"],
    "certifications": [
      {
        "name": "AWS Solutions Architect",
        "issuer": "Amazon",
        "year": "2022",
        "expiry": null,
        "credential_id": null,
        "url": "https://aws.amazon.com/certification/verify"
      }
    ],
    "awards": [{ "title": "Hackathon Winner", "issuer": "DevFest 2023", "year": "2023", "description": null }],
    "projects": [
      {
        "name": "open-resume",
        "description": "Open-source resume builder",
        "url": "https://github.com/janesmith/open-resume",
        "technologies": ["React", "TypeScript"],
        "highlights": ["2 000 GitHub stars"]
      }
    ],
    "languages": [
      { "language": "English", "proficiency": "Native" },
      { "language": "Spanish", "proficiency": "Intermediate" }
    ],
    "volunteer_work": [],
    "interests": ["Open source", "Rock climbing"],
    "references": []
  }
}
```

### Retrieve a stored result

```bash
curl http://localhost:8000/api/resume/3fa85f64-5717-4562-b3fc-2c963f66afa6 \
  | python -m json.tool
```

### Health check

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

---

## Using Postman

Make sure the API is running (`uvicorn app.main:app --reload`) before sending any request.

### 1 — Upload a resume (`POST /api/upload`)

| Setting | Value |
|---|---|
| **Method** | `POST` |
| **URL** | `http://localhost:8000/api/upload` |
| **Body tab** | `form-data` |
| **Key** | `file` — set the type dropdown to **File** |
| **Value** | click **Select Files** and choose your `.pdf` or `.docx` |

Steps in Postman:
1. Open a new request tab and set the method to **POST**.
2. Enter `http://localhost:8000/api/upload` as the URL.
3. Click the **Body** tab → select **form-data**.
4. Add a key named `file`, open the **type** dropdown on the right side of the key field, and change it from `Text` to **File**.
5. Click **Select Files** in the value column and pick your resume file.
6. Click **Send**.

The response body will contain the full parsed JSON including `document_id` — copy that ID for the next request.

```json
{
  "document_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "filename": "resume.pdf",
  "status": "completed",
  "data": { ... }
}
```

---

### 2 — Retrieve a stored result (`GET /api/resume/{document_id}`)

| Setting | Value |
|---|---|
| **Method** | `GET` |
| **URL** | `http://localhost:8000/api/resume/3fa85f64-5717-4562-b3fc-2c963f66afa6` |

Steps in Postman:
1. Open a new request tab and set the method to **GET**.
2. Paste `http://localhost:8000/api/resume/<document_id>` replacing `<document_id>` with the UUID returned by the upload call.
3. Click **Send**.

Returns the same `UploadResponse` shape as the upload endpoint, or a `404` error if the ID is not found.

---

### 3 — Health check (`GET /health`)

| Setting | Value |
|---|---|
| **Method** | `GET` |
| **URL** | `http://localhost:8000/health` |

Returns `{"status": "ok"}` when the service is running.

---

### 4 — Explore interactively via Swagger UI

FastAPI ships a built-in interactive docs page. Open **[http://localhost:8000/docs](http://localhost:8000/docs)** in your browser. Every endpoint is listed there — click **Try it out**, attach your file or paste a `document_id`, and hit **Execute**. The docs page also shows the full request/response schemas.

---

## Testing

```bash
pytest
```

All 37 tests run without a real API key or database — the LLM provider is fully mocked.

```
tests/test_llm_service.py::TestStripJsonFences::test_removes_json_fenced_block PASSED
tests/test_llm_service.py::TestStripJsonFences::test_removes_plain_backtick_block PASSED
tests/test_llm_service.py::TestStripJsonFences::test_passthrough_when_no_fences PASSED
tests/test_llm_service.py::TestParseAndValidate::test_valid_json_returns_resume_data PASSED
tests/test_llm_service.py::TestParseAndValidate::test_empty_json_object_succeeds PASSED
tests/test_llm_service.py::TestExtractResume::test_success_on_first_attempt PASSED
tests/test_llm_service.py::TestExtractResume::test_success_on_repair_retry PASSED
tests/test_llm_service.py::TestExtractResume::test_raises_after_both_failures PASSED
tests/test_parser.py::TestExtractTextPDF::test_returns_non_empty_string PASSED
tests/test_parser.py::TestExtractTextDOCX::test_returns_non_empty_string PASSED
tests/test_parser.py::TestUnsupportedFileType::test_txt_raises PASSED
tests/test_parser.py::TestEmptyDocument::test_blank_pdf_raises PASSED
... (37 passed)
```

---

## Error Handling

Every error path — including FastAPI's own validation errors — returns the same `ErrorResponse` shape:

```json
{ "detail": "human-readable message", "status_code": 415 }
```

| HTTP Code | Condition |
|---|---|
| `415` | File is not PDF or DOCX |
| `413` | File exceeds `MAX_FILE_SIZE_MB` |
| `422` | No extractable text in document (blank PDF/DOCX) |
| `422` | Missing required request fields |
| `502` | LLM returned invalid JSON after initial attempt + repair retry |
| `404` | `document_id` not found |
| `500` | Unexpected server error (traceback logged, never exposed to client) |

---

## Repository Layout

```
resume-parser/
├── CLAUDE.md                  # Locked architecture decisions
├── README.md                  # This file
├── VERIFICATION.md            # Full A–H verification checklist with evidence
├── requirements.txt           # Runtime dependencies (exact pins, Python 3.11/3.12)
├── requirements-dev.txt       # Dev tooling — pytest, ruff, mypy
├── .env.example               # Template — copy to .env and fill in keys
├── .env                       # Local secrets — git-ignored
├── pytest.ini                 # testpaths = tests
├── conftest.py                # sys.path setup for pytest
│
├── app/
│   ├── main.py                # FastAPI app, routes, all exception handlers
│   ├── config.py              # Settings(BaseSettings) — reads from .env
│   ├── models.py              # Pydantic models (ResumeData and 11 sub-models)
│   ├── storage.py             # SQLite layer — init_db, save_resume, get_resume
│   ├── errors.py              # Exception location index
│   └── services/
│       ├── parser.py          # PDF/DOCX text extraction + UnsupportedFileTypeError, EmptyDocumentError
│       └── llm_service.py     # LLMProvider Protocol + Groq/Gemini/OpenAI/Anthropic/Ollama + extract_resume
│   └── utils/
│       └── logger.py          # loguru setup with per-request document_id context
│
├── ui/
│   └── streamlit_app.py       # Streamlit UI — HTTP only, zero imports from app/
│
├── tests/
│   ├── conftest.py            # Fixtures: sample PDF/DOCX bytes, valid JSON
│   ├── test_parser.py         # PDF extraction, DOCX extraction, error paths
│   └── test_llm_service.py    # JSON fences, parse+validate, retry logic (all mocked)
│
└── data/
    └── uploads/               # Raw uploaded files — git-ignored except .gitkeep
```

---

## Design Decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| **Synchronous processing** | `POST /api/upload` blocks until extraction completes — simple error model, immediate response | Long LLM calls tie up the HTTP connection; see "At Scale" below |
| **LLM provider as a swappable Protocol** | Swap Groq ↔ Gemini ↔ OpenAI ↔ Ollama with one env-var change — Groq/Gemini use the existing `openai` package with a custom `base_url`, so no new dependencies | Thin `complete(str) → str` contract; providers handle their own retries |
| **One repair retry** | LLMs occasionally emit malformed JSON; a single self-correcting prompt recovers most cases cheaply | Doesn't help if the model fundamentally cannot follow the schema |
| **All fields Optional** | Resume parsing is inherently lossy — missing sections must succeed, not fail | Downstream consumers must handle `null` / empty arrays defensively |
| **SQLite + WAL mode** | Zero infrastructure, stdlib `sqlite3`, safe concurrent reads | Single writer; horizontal scaling requires migrating to Postgres |
| **Uniform ErrorResponse** | Every HTTP error returns `{"detail":"…","status_code":N}` — no mix of shapes | Requires custom `RequestValidationError` handler to override FastAPI's default |
| **Groq / Gemini as defaults** | Both offer a generous free tier; no billing required to evaluate the project | Rate limits apply at high volume |
| **Regex URL pre-extraction** | URLs are found deterministically before the LLM runs; the model only categorises, never discovers | Regex won't catch highly unusual URL formats, but covers all practical cases |
| **Anti-hallucination prompt rules** | Explicit constraints ("one title + one date range = one entry", "count before writing") prevent invented or duplicated roles | Adds prompt length; very small context cost |
| **Schema-driven prompt** | `_RESUME_SCHEMA` is auto-generated from `ResumeData.model_json_schema()` at startup — adding a new field to the Pydantic model automatically updates the prompt | |

---

## What I Would Do at Scale

| Concern | Current (MVP) | At Scale |
|---|---|---|
| **File storage** | Local disk `data/uploads/` | S3 / GCS with pre-signed URLs; decouple storage from compute |
| **Processing** | Synchronous in the HTTP request | Async job queue (Celery + Redis or AWS SQS); `POST /upload` returns `202 Accepted` with a `job_id`; client polls `GET /resume/{id}` |
| **Database** | SQLite (single file) | PostgreSQL with connection pooling (asyncpg + SQLAlchemy async) |
| **LLM cost** | No caching | Cache results by file SHA-256 hash to avoid re-processing identical uploads |
| **Auth** | None | JWT or API-key middleware; per-user document isolation |
| **Rate limiting** | None | Token-bucket limiter per API key (slowapi or an API gateway) |
| **Observability** | loguru stdout | Structured JSON logs → Datadog / Grafana Loki; traces via OpenTelemetry |
| **Model selection** | Single provider per deploy | Route by file complexity — fast/cheap model for short CVs, larger model for dense technical resumes |
| **Extraction quality** | Single LLM pass + one repair retry | Structured output mode (OpenAI / Groq) or multi-step chain: extract → validate → fill-gaps |
