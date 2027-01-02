# Group2 Academy AI

AI-powered APPSC Group 2 preparation platform built as two independently runnable applications:

- `frontend/` — React + TypeScript + Vite + Tailwind CSS (PWA)
- `backend/` — Python + Flask + SQLAlchemy + Alembic + Supabase / Groq integration

This repository contains the canonical PostgreSQL/Supabase database and storage integrations, direct
Google sign-in plus Flask-managed email/password accounts, and database-backed role authorization.
Supabase Auth is no longer used.

## Prerequisites

- Node.js 20+ and npm 10+
- Python 3.11+ and pip

## Quick start

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
Copy-Item .env.example .env            # macOS/Linux: cp .env.example .env
flask --app run db upgrade
python run.py
```

The API listens on `http://127.0.0.1:5000` by default. With no `DATABASE_URL` set, local development
uses SQLite (`backend/instance/group2_dev.db`). Local Alembic migrations create the auth tables.
Set `DATABASE_URL` to PostgreSQL for production-like feature-schema testing; apply the canonical SQL
migrations separately as described in [docs/database.md](docs/database.md).

Verify:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/v1/health
```

### 2. Frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to `http://127.0.0.1:5000` so no CORS setup is
needed in development.

### Install and use the PWA

The service worker is enabled in production builds (not the Vite development server). Test the
installable build with:

```powershell
cd frontend
npm run build
npm run preview
```

Open the preview URL in a supported browser. Use the browser's **Install app** action (desktop or
Android) or **Add to Home Screen** on iOS. Production deployment must use HTTPS. Students can
download an opened lesson from the classroom toolbar; lesson copies, notes, queued progress, and
pending assessment submissions are stored in IndexedDB under the signed-in user's ID. When offline,
the app can restore the last server-verified profile only while the matching application session is
still present; session tokens are kept in the current browser tab and are never copied into offline
storage. Queued work synchronizes while
the app is open after connectivity returns, with a manual retry fallback; background sync is not
configured. Workbox
pre-caches only application assets and the navigation shell; authenticated API responses are never
put in a shared service-worker cache. Pending assessment answers remain ungraded until the server
confirms submission.

Push delivery and notification preferences are not implemented in this deployment: they require
VAPID keys, subscription and preference APIs, and a server-side push provider/worker. Browser
notification permission alone does not enable push.

## Environment variables

| File | Variable | Purpose |
| --- | --- | --- |
| `backend/.env` | `SECRET_KEY` | Flask session secret (required in production) |
| `backend/.env` | `DATABASE_URL` | PostgreSQL URL; blank → local SQLite |
| `backend/.env` | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Backend-only private Supabase Storage access (not authentication) |
| `backend/.env` | `GOOGLE_CLIENT_ID` | Verifies Google ID tokens; must match the frontend client ID |
| `backend/.env` | `FRONTEND_BASE_URL` | Base origin for email verification and reset links |
| `backend/.env` | `EMAIL_SMTP_HOST/PORT/USERNAME/PASSWORD`, `EMAIL_FROM_ADDRESS`, `EMAIL_USE_TLS` | Verification and password-recovery mail |
| `backend/.env` | `AUTH_RATE_LIMIT` | Authentication endpoint rate limit |
| `backend/.env` | `GROQ_API_KEY`, `GROQ_MODEL` | AI engine credentials |
| `backend/.env` | `LOG_LEVEL`, `LOG_FORMAT` | `json` (default) or `console` logging |
| `frontend/.env` | `VITE_API_BASE_URL` | API prefix, default `/api/v1` |
| `frontend/.env` | `VITE_API_PROXY_TARGET` | Dev proxy target |
| `frontend/.env` | `VITE_GOOGLE_CLIENT_ID` | Public Google OAuth web-client ID (never a client secret) |

See `backend/.env.example` and `frontend/.env.example` for all options.

For Google sign-in, create an OAuth **Web application** client in Google Cloud Console, add
`http://localhost:5173` to authorized JavaScript origins, and place the same client ID in
`VITE_GOOGLE_CLIENT_ID` and backend `GOOGLE_CLIENT_ID`. Do not put the Google client secret in Vite.
For email/password registration and recovery, configure an SMTP relay in the backend environment;
those actions return an explicit error until SMTP is configured.

## Health-check endpoints

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/v1/health/live` | Liveness probe (`200`) |
| GET | `/api/v1/health` | Readiness probe including database check (`503` if degraded) |
| POST | `/api/v1/auth/register`, `/login`, `/google` | Email/password account creation and sign-in; Google ID-token exchange |
| POST | `/api/v1/auth/verify-email`, `/resend-verification`, `/forgot-password`, `/reset-password` | Single-use email verification and recovery links |
| GET | `/api/v1/auth/me` | Verifies app-issued bearer token, returns DB-backed role + permissions |
| POST | `/api/v1/auth/session` | Protected session check |
| POST | `/api/v1/auth/logout` | Protected logout; revokes the active application session |
| GET | `/api/v1/auth/admin/ping` | Admin-only RBAC verification endpoint |

Every response includes an `X-Request-ID` header, correlated with structured JSON logs.

## Official APPSC syllabus workflow

Administrators can upload a notification PDF at `/admin/syllabus`. The backend validates the PDF,
stores it privately, extracts embedded page text with PyMuPDF (without OCR), then uses Groq and
Pydantic to build a source-referenced syllabus draft with preliminary and main stages kept separate.
Image-only pages are flagged as unreadable and require an administrator transcription; they are not
sent through OCR. Administrators can correct page transcriptions
and syllabus wording against the original PDF, resolve non-critical warnings, and approve or reject it.
Critical source mismatches must be corrected. Approval publishes a new
immutable version and archives the prior active version; AI output is never published automatically.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/admin/notifications/upload` | Upload an official PDF (optional `revision_of_id`) |
| POST | `/api/v1/admin/notifications/{id}/extract` | Extract page text and classify syllabus |
| GET | `/api/v1/admin/notifications/{id}/preview` | Review pages, hierarchy, warnings, and versions |
| PUT | `/api/v1/admin/notifications/{id}/syllabus` | Save administrator corrections |
| POST | `/api/v1/admin/notifications/{id}/approve` | Publish only after explicit human verification |
| POST | `/api/v1/admin/notifications/{id}/reject` | Reject an extraction with a reason |
| GET | `/api/v1/syllabus/active` | Read the active approved syllabus |

Configure `GROQ_API_KEY`, `GROQ_SYLLABUS_MODEL`, `SUPABASE_URL`, and
`SUPABASE_SERVICE_ROLE_KEY` in `backend/.env`; create the configured Supabase Storage bucket as
**private**. PDF text must be embedded and selectable for automatic extraction.

## Student classroom

Students can open the Classroom from their schedule to study the published bilingual lesson,
navigate the official syllabus, save section notes/bookmarks, and self-report reviewed/completed
sections. Scrolling only indicates reading position and never counts as lesson completion. The
server unlocks topic quizzes only after all required sections are explicitly checked and the student
confirms completion. Apply canonical migration `012_classroom_verified_progress.sql` after
migrations 001–011 before testing the classroom against Supabase PostgreSQL.

## Quizzes and mock examinations

The assessment module provides topic/unit/subject/cumulative practice and configurable screening or
mains assessments. Administrators must verify every question and configure marking rules from a
reviewed exam pattern before publishing; AI-generated questions are always drafts. Attempt questions,
answers and grading rules are snapshotted, answer keys stay server-side until submission, and the
backend grades attempts and serves review/analytics. No APPSC marking scheme or question bank is
seeded by default. Apply canonical migration `013_quiz_mock_assessment_system.sql` after migrations
001–012 before using this feature with Supabase PostgreSQL.

## Student dashboard and intelligent revision

The student dashboard and learning analytics use the active approved syllabus, explicitly confirmed
classroom completions, and submitted or expired server-graded assessment attempts. Weak areas are
classified only after the configured minimum answered-question count, assessment count, confidence,
and accuracy threshold are met. Those thresholds are configurable with
`ANALYTICS_WEAK_MIN_QUESTIONS`, `ANALYTICS_WEAK_MIN_ASSESSMENTS`,
`ANALYTICS_WEAK_MIN_CONFIDENCE`, and `ANALYTICS_WEAK_ACCURACY_THRESHOLD`.

Completed topics receive a persisted first review due in one day; successful reviews advance through
3, 7, 14, and 30-day intervals. Low quiz performance shortens or resets the interval. Review time is
measured from server-recorded start and completion timestamps. Apply
`014_student_dashboard_revision.sql` after migrations 001–013 when using Supabase PostgreSQL.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/learning/dashboard` | Student-specific dashboard, progress, activity, results, and revision tasks |
| GET | `/api/v1/learning/analytics` | Coverage, answer and mock metrics, trends, and evidence-qualified weak areas |
| POST | `/api/v1/learning/revision/sync` | Idempotently reconcile reviews against completed topics and current performance |
| GET | `/api/v1/learning/revision/tasks` | List the authenticated student’s pending tasks, optionally by date |
| POST | `/api/v1/learning/revision/tasks/{id}/start` | Start a server-timed review |
| POST | `/api/v1/learning/revision/tasks/{id}/complete` | Save review outcome and schedule the next interval |
| GET | `/api/v1/learning/revision/history` | Read the authenticated student’s review history |
| GET | `/api/v1/learning/revision/notifications` | List due in-app revision reminders |
| PUT | `/api/v1/learning/revision/notifications/{id}/read` | Mark an owned reminder as read |

## AI doubt assistant

The student doubt assistant uses only the current published bilingual lessons and approved lesson
references. Administrators can rebuild its chunk index with `POST /api/v1/admin/doubt/index`.
Chunks retain lesson/reference IDs, section keys, topic and subject IDs, and source pages. The
multilingual `intfloat/multilingual-e5-small` FastEmbed model creates 384-dimensional vectors;
PostgreSQL stores/searches vectors with pgvector cosine distance. Groq generates a bilingual
structured answer from retrieved chunks. The answer's citations are built from those database
records, not from model-generated URLs. Low-confidence or empty retrieval returns a limitation
message instead of calling Groq. Chat history is private to the authenticated student.

The first index run downloads the embedding model to the backend host. Configure
`RAG_EMBEDDING_MODEL`, `RAG_CHUNK_CHARACTERS`, `RAG_MIN_SIMILARITY`, `GROQ_DOUBT_MODEL`, and
`GROQ_DOUBT_TIMEOUT_SECONDS` as needed. Apply migration
`016_doubt_assistant_current_affairs.sql` after migrations 001–015; this enables the Supabase
`vector` extension and creates private chat/RAG tables and RLS policies.
Apply `017_current_affairs_quiz_answer_isolation.sql` afterward to prevent direct student
database reads of quiz answer keys.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/doubt/ask` | Ground a Telugu or English question in approved content |
| GET | `/api/v1/doubt/conversations` | List this student's conversations |
| GET | `/api/v1/doubt/conversations/{id}` | Read owned conversation messages and citations |
| DELETE | `/api/v1/doubt/conversations/{id}` | Soft-delete an owned conversation |
| GET | `/api/v1/doubt/suggestions` | Suggest topics from published lessons |
| POST | `/api/v1/admin/doubt/index` | Rebuild chunks from published lessons and approved references |

## Daily current affairs

Current affairs reuse the existing `current_affairs` and shared `bookmarks` tables. Admin APIs
support manual drafts and Groq-assisted bilingual preparation from administrator-supplied source
text. Entries follow the backend-enforced `DRAFT → AI_GENERATED → UNDER_REVIEW → VERIFIED →
PUBLISHED → ARCHIVED` workflow. Verification records the administrator and source details; only
verified entries can be published, and published entries cannot be edited in place. Each edit and
workflow action creates a recoverable version. AI preparation does not fetch or invent news sources,
and does not publish content.

Student APIs expose only published, non-deleted entries, support date/category/search filters,
bookmarks, and server-graded practice questions (answer keys are withheld until quiz submission).
The grading endpoint requires answers for every question before it returns answer keys and
explanations; question rows are not directly selectable by authenticated client roles.
Categories are `andhra_pradesh`, `national`, `international`, `economy`, `science_technology`,
`environment`, `government_schemes`, `appointments`, `awards`, and `sports`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/current-affairs` | Browse published entries with date/category/search filters |
| GET | `/api/v1/current-affairs/{id}` | Read a published bilingual article, sources, and answer-hidden MCQs |
| PUT | `/api/v1/current-affairs/{id}/bookmark` | Save/remove an authenticated student's bookmark |
| GET | `/api/v1/current-affairs/bookmarks` | List the authenticated student's saved articles |
| POST | `/api/v1/current-affairs/{id}/quiz` | Submit answers and receive server-side grading |
| GET/POST | `/api/v1/admin/current-affairs` | Search entries / create a manual draft |
| PUT | `/api/v1/admin/current-affairs/{id}` | Edit an unverified draft and create a version |
| POST | `/api/v1/admin/current-affairs/generate` | Prepare an unverified draft from supplied source text |
| POST | `/api/v1/admin/current-affairs/{id}/submit` | Submit draft for review |
| POST | `/api/v1/admin/current-affairs/{id}/verify` | Verify bilingual content and supporting sources |
| POST | `/api/v1/admin/current-affairs/{id}/publish` | Publish verified content |
| POST | `/api/v1/admin/current-affairs/{id}/archive` | Archive a published entry |
| GET | `/api/v1/admin/current-affairs/{id}/history` | Read editor and workflow version history |

## API response contract

Success:

```json
{ "data": { "status": "ok" }, "request_id": "..." }
```

Error:

```json
{ "error": { "code": "not_found", "message": "..." }, "request_id": "..." }
```

## Scripts

### Frontend (`cd frontend`)

| Command | Description |
| --- | --- |
| `npm run dev` | Start Vite dev server |
| `npm run build` | Strict TypeScript check + production build |
| `npm run typecheck` | `tsc -b --noEmit` |
| `npm run lint` | ESLint (strict type-checked rules) |
| `npm run format` | Prettier write |
| `npm run test` | Vitest + Testing Library |

### Backend (`cd backend`)

| Command | Description |
| --- | --- |
| `python run.py` | Start Flask dev server |
| `pytest` | Run automated tests with coverage |
| `ruff check .` | Lint Python source |
| `mypy app` | Strict type checking |
| `flask --app run db migrate` | Generate local SQLite Alembic migration |
| `python -m db.run_migrations` | Apply canonical Supabase/PostgreSQL SQL migrations |
| `python -m db.run_migrations --demo-seed` | Apply migrations + labeled demo seed (non-production) |
| `python scripts/validate_database.py` | Local PostgreSQL 18 migration + RLS + constraint test run |

## Directory overview

```
frontend/src/
  app/            App entry, providers, top-level pages
  components/     Shared UI (ErrorBoundary, LoadingState, ErrorState, ...)
  features/       Feature-based modules (auth, dashboard, syllabus, ...)
  hooks/          Shared React hooks
  layouts/        Responsive AppShell + Student/Teacher/Admin layouts
  lib/            Env validation, QueryClient
  routes/         Route tree and role-based guards
  services/       Axios client and API services
  stores/         Zustand client state
  types/          Shared TypeScript contracts
  utils/          Error normalization and helpers

backend/app/
  config/         Pydantic settings
  extensions/     SQLAlchemy, Migrate, logging
  common/         Error hierarchy, responses, security, health
  middleware/     Request ID + structured access logging
  api/            /api/v1 blueprint aggregation
  modules/        auth, users, syllabus, teachers, scheduling, lessons,
                  quizzes, revision, admin, current_affairs, doubt_assistant
migrations/       Alembic revisions (local SQLite dev)
  db_models/      Canonical PostgreSQL/Supabase SQLAlchemy ORM models
  db/
    migrations/   Canonical PostgreSQL SQL migrations (001–018)
    seeds/        Clearly labeled demonstration seed
    run_migrations.py
  scripts/        validate_database.py (local PostgreSQL 18 validation)
tests/            Pytest suite
```

## Database

See [docs/database.md](docs/database.md) for the ERD ([docs/erd.mmd](docs/erd.mmd)),
table inventory, index strategy, RLS/column-level security, migration runner, demo seed,
and automated PostgreSQL tests.

## Architecture

See [docs/architecture.md](docs/architecture.md) for layer responsibilities, request flow,
authentication strategy, and phase roadmap.

See [docs/production-readiness.md](docs/production-readiness.md) for the current integration matrix,
verified test results, security finding, deployment blockers, and launch checklist.

## Roadmap

- **Phase 1 (complete):** Foundation, configuration, health check, auth verification, protected routes, tests.
- **Phase 2 (database + auth complete):** Canonical PostgreSQL schema, RLS + column-level security, SQLAlchemy models, Google/password auth + DB-backed RBAC. Next: syllabus/subjects/teachers/scheduling CRUD APIs.
- **Phase 3:** Lessons, classroom, quizzes, examinations, Groq AI engine.
- **Phase 4:** Analytics, spaced-repetition revision, current affairs, admin tooling, production hardening.
