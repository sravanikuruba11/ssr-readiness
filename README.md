# SSR Readiness Score

A full-stack web application for pre-submission review of NAAC Self Study Reports (SSR). Upload an SSR PDF/DOCX, extract text, detect criterion sections, run deterministic completeness and evidence checks, produce a scored readiness report, and export a PDF.

## Stack

- **Frontend** — Next.js 14 App Router · TypeScript · custom CSS
- **Backend** — Python 3.12+ · FastAPI · SQLAlchemy 2
- **Database** — PostgreSQL (production) · SQLite (local dev fallback)
- **Document parsing** — PyMuPDF (PDF) · python-docx (DOCX)
- **PDF reports** — ReportLab
- **Analysis** — deterministic heuristics; no content is sent to an AI provider
- **Migrations** — Alembic

> This is an illustrative implementation. Criterion rules and scoring weights are
> configurable defaults; review them against the applicable accreditation framework
> before institutional use.

---

## Running locally

### Backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

The direct backend run uses a local `backend/ssr_readiness.db` SQLite file by default
(created automatically via `Base.metadata.create_all` on startup).

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local   # set NEXT_PUBLIC_API_URL if needed
npm run dev
```

Open http://localhost:3000.

### Docker Compose

```bash
docker compose up --build
```

Starts the FastAPI backend (port 8000) and PostgreSQL 16 (port 5432).

---

## Database migrations (Alembic)

Migrations live in `backend/migrations/`.

### First-time setup on a new database

```bash
cd backend
# Apply all migrations:
alembic upgrade head
```

### Existing database bootstrapped without migrations

If the database was created by an earlier `create_all()` call and has no
`alembic_version` table, stamp it at the initial revision before running
future migrations:

```bash
alembic stamp 0001
```

### Common commands

```bash
alembic current          # show applied revision
alembic history          # list all revisions
alembic upgrade head     # apply all pending migrations
alembic downgrade -1     # roll back one revision
alembic downgrade base   # roll back everything

# Generate a new auto-detected migration after changing models:
alembic revision --autogenerate -m "describe the change"
```

The database URL is read from the `DATABASE_URL` environment variable.
Never set it in `alembic.ini`.

---

## Supported inputs

- PDF (`.pdf`) via PyMuPDF
- DOCX (`.docx`) via python-docx
- Optional institution profile and multiple supporting-evidence files
- Maximum combined upload size: 20 MB (configurable via `MAX_UPLOAD_MB`)
- Scanned PDFs with no selectable text are rejected; OCR is not included

---

## Scoring model

Each detected criterion is scored 0–100 using deterministic checks:

| Check | Points |
|---|---|
| Criterion content present | 40 |
| Evidence / reference signal present | 25 |
| Minimum text coverage (400 chars) | 20 |
| Numeric / table-like supporting data | 15 |

Overall readiness is the mean of detected criterion scores. Missing criteria are reported as critical gaps and excluded from the mean. These are illustrative heuristic rules, not official accreditation weights. Customise `app/core/rules.py` to match your framework.

---

## API

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | — | Health check |
| `POST` | `/api/v1/auth/register` | — | Create account and start session |
| `POST` | `/api/v1/auth/login` | — | Authenticate and start session |
| `GET` | `/api/v1/auth/me` | ✓ | Return current account |
| `PATCH` | `/api/v1/auth/profile` | ✓ | Update full name and institution name |
| `POST` | `/api/v1/auth/logout` | ✓ | Revoke current session |
| `POST` | `/api/v1/analyze` | ✓ | Multipart upload → structured JSON + DB persist |
| `GET` | `/api/v1/analyses` | ✓ | Paginated analysis history (institution-scoped) |
| `GET` | `/api/v1/analyses/{id}` | ✓ | Full result for one analysis |
| `POST` | `/api/v1/report` | ✓ | JSON result → downloadable PDF |
| `POST` | `/api/v1/leads` | ✓ | Persist consent-based contact request |

---

## Privacy and security notes

- Uploaded documents and extracted text are processed in memory and never persisted. Structured analysis results (scores, findings, filenames) are saved in the database scoped to the institution.
- Passwords are stored as Argon2 hashes. Sessions use a random, revocable token stored hashed in the database; the token is sent in an `HttpOnly`, `SameSite=Lax` cookie.
- Analysis history is institution-scoped: a user can only retrieve analyses whose `institution_name` matches their own.
- Lead submissions are persisted to the database. Duplicate emails are accepted. Implement a deletion/unsubscribe endpoint before public use.
- Configure HTTPS, `AUTH_COOKIE_SECURE=true`, and `FRONTEND_ORIGINS` before deploying.
- Add rate limiting, email verification, password reset, and account deletion before public production use.
- Do not upload confidential student or staff records to an unapproved environment.

---

## Tests

```bash
cd backend
pytest
```

52 tests across 7 files covering auth, document parsing, analysis, profile update, lead persistence, analysis history API, and file uploads.
