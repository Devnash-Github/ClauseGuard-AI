# ClauseGuard AI

AI-powered contract review and redlining. ClauseGuard AI helps organizations review vendor
contracts against their internal legal and procurement playbook, with uncertain findings routed
to human reviewers.

**Status: working MVP.** Upload a PDF or DOCX, run the five-agent analysis, review each redline, and
download the reviewed document. AI output is a negotiation suggestion, not legal advice, and nothing
is applied without a recorded human decision.

## Technology stack

| Layer    | Tools                                                                  |
| -------- | ---------------------------------------------------------------------- |
| Frontend | React, Vite, JavaScript, Tailwind CSS, React Router, Lucide React       |
| Backend  | Python 3.12, FastAPI, Uvicorn, Pydantic, SQLAlchemy 2.x, Psycopg 3      |
| AI       | LangGraph, LangChain, Groq (`gpt-oss-120b`, with `gpt-oss-20b` as validator) |
| Search   | `all-MiniLM-L6-v2` embeddings, run locally through fastembed (ONNX)     |
| Files    | PyMuPDF, python-docx                                                   |
| Database | PostgreSQL 16 with pgvector, run with Docker Compose                    |

## How it works

```text
upload -> extract text -> START
  1 extraction    clauses from numbering and headings (LLM only if the structure is unclear)
  2 compliance    hybrid retrieval, then a deterministic check and an LLM assessment per rule
  3 risk          severity, confidence score, route
      router      no supported violation, or low confidence -> human review
  4 redline       replaces only the passage that breaks the rule
  5 validation    different model, plus the deterministic check on the revised clause
      failed      one retry with feedback, then human review
END -> reviewer accepts, rejects, modifies or escalates -> DOCX export
```

**Hybrid retrieval.** Rules are matched by category terms in PostgreSQL and by pgvector cosine
similarity (top 3, at least 0.35). The results are merged by rule ID.

**Compliance.** Numeric rules (liability, termination, renewal, payment) are decided by code, and the
LLM cannot overrule them. For other rules, disagreement between code and LLM goes to a person. Evidence
must be an exact quote from the clause, otherwise no violation is reported.

**Confidence** is a weighted heuristic, not a calibrated probability: extraction 15%, retrieval 15%,
evidence 25%, rule match 25%, validation 20%. High is 0.85 or more, medium 0.60 or more. The route is
chosen before validation, using the other four factors.

**Governing law** always goes to a reviewer until approved jurisdictions are added to rule R7 in
`backend/app/database/playbook.py`.

## Project structure

```text
clauseguard-ai/
├── frontend/src/
│   ├── components/        Upload, finding, review and shared UI
│   ├── hooks/             Data loading and backend status
│   ├── pages/             One component per route
│   └── services/          Backend API client
├── backend/
│   ├── app/
│   │   ├── agents/        The five agents
│   │   ├── graph/         LangGraph workflow
│   │   ├── retrieval/     Embeddings and hybrid retrieval
│   │   ├── services/      Documents, segmentation, rule checks, LLM client, reviews, export
│   │   ├── database/      Models, playbook, setup and ingestion
│   │   ├── schemas/       API and workflow types
│   │   ├── api/  core/    Routes, settings
│   │   └── main.py
│   └── tests/
├── sample_data/           Synthetic Northwind contract and its generator
└── docker-compose.yml     PostgreSQL + pgvector
```

## Prerequisites

- Docker with Docker Compose
- Python 3.12
- Node.js 22.12 or later

## Setup

Commands are for PowerShell, run from the project root. On macOS or Linux use `cp`, `python3.12`
and `.venv/bin/python` instead.

### 1. Environment files

```powershell
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
```

Replace `YOUR_PASSWORD` in **both** `.env` and `backend/.env` with the same strong password.
Use letters and digits only, or URL-encode it in `DATABASE_URL`.

| File            | Variable            | Purpose                                 |
| --------------- | ------------------- | --------------------------------------- |
| `.env`          | `POSTGRES_PASSWORD` | Database password used by Docker Compose |
| `.env`          | `GROQ_API_KEY`      | Required for analysis                    |
| `.env`          | `GROQ_MODEL`, `GROQ_VALIDATION_MODEL` | Must be available to your key |
| `.env`          | `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL` | `local` and a 384-dimensional model |
| `backend/.env`  | `DATABASE_URL`      | SQLAlchemy connection URL (required)     |
| `backend/.env`  | `CORS_ORIGINS`      | Comma-separated allowed browser origins  |
| `backend/.env`  | `APP_ENV`           | Environment name                         |
| `frontend/.env` | `VITE_API_URL`      | Backend base URL                         |

Settings in `backend/.env` override the root `.env`. `.env` files are ignored by Git. Never commit them.

### 2. Install dependencies

If `python --version` is not 3.12, use the full path, for example
`& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"`.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
npm install --prefix frontend
```

## Running the project

### Database

```powershell
docker compose up -d --wait     # start and wait until healthy
docker compose ps               # status
docker compose down             # stop, keeping data
```

pgvector is enabled by `backend/app/database/init.sql` when the data volume is first created.
PostgreSQL also reads the password only at that point: changing `.env` later does not change the
password of an existing volume.

### Backend (new terminal)

```powershell
cd backend
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

On startup the backend creates missing tables and loads the playbook. The first start downloads the
embedding model (about 90 MB). To do this by hand, for example after editing the playbook:

```powershell
cd backend
.venv/Scripts/python -m app.database.init_db
```

Table creation does not alter existing tables. After changing a model, migrate or recreate the table.

### Frontend (new terminal)

```powershell
cd frontend
npm run dev
```

## Local URLs

| Service            | URL                        |
| ------------------ | -------------------------- |
| Frontend           | http://localhost:5173      |
| Backend            | http://localhost:8000      |
| Interactive docs   | http://localhost:8000/docs |
| PostgreSQL         | localhost:5432             |

## Try it

1. Open http://localhost:5173/contracts and upload `sample_data/northwind_vendor_contract.pdf`.
2. Choose **Analyse contract**. Expect eight clauses, five violations, one item to review, one compliant
   liability cap and an observation outside the playbook. The AI may add other observations.
3. Open a finding, compare the wording, and record a decision.
4. Choose **Export DOCX**.

The sample is a **synthetic demonstration contract**, not a real agreement or the original assignment
attachment. To rebuild it, run `backend/.venv/Scripts/python sample_data/generate_northwind_contract.py`.
This needs LibreOffice, or Docker to run it in a container.

## API endpoints

| Method | Path                              | Description                                          |
| ------ | --------------------------------- | ---------------------------------------------------- |
| POST   | `/api/contracts/upload`           | Upload a PDF or DOCX (10 MB limit) and extract text   |
| POST   | `/api/contracts/{id}/analyse`     | Start the analysis. Returns 202                       |
| GET    | `/api/contracts`                  | List contracts                                       |
| GET    | `/api/contracts/{id}`             | Status, progress, clauses and summary                 |
| GET    | `/api/contracts/{id}/findings`    | Findings with risk, redline and decisions             |
| GET    | `/api/contracts/{id}/redlines`    | Redlines with validation results                      |
| PATCH  | `/api/redlines/{id}/decision`     | Accept, reject, modify or escalate a redline          |
| PATCH  | `/api/findings/{id}/decision`     | Accept as written, or escalate, when there is no redline |
| GET    | `/api/contracts/{id}/export`      | Download the review as DOCX                           |
| GET    | `/api/dashboard`, `/api/playbook`, `/api/review-history`, `/api/system` | Data for the matching pages |
| GET    | `/`, `/health`                    | Application information and health                     |
| GET    | `/health/db`                      | Queries PostgreSQL and pgvector. 503 when unreachable |

## Tests

```powershell
cd backend
.venv/Scripts/python -m pytest                        # needs the database running
.venv/Scripts/python -m pytest -m "not integration"   # no database needed
```

Tests use a separate `clauseguard_test` database and a fake LLM. They never call Groq.

## Known limits

- There is no sign-in. The reviewer name is self-declared, so the audit trail does not prove identity.
- Scanned PDFs need OCR first.
- Contract text is sent to Groq for analysis. Use only documents you may share with that provider.
- The workflow has no LangGraph checkpointing. Results and pending reviews are stored in PostgreSQL, but an
  analysis cut off by a restart is marked as failed and must be run again.
- The deterministic checks understand common English wording. Unusual drafting relies on the LLM and gets
  lower confidence.
- Low Groq rate limits can slow an analysis down or make it fail with a clear message.
