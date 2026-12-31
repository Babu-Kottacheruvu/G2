# Architecture — Group2 Academy AI

## Overview

The platform is split into two independently deployable applications:

1. **Frontend (SPA/PWA)** — React 18, TypeScript (strict), Vite, Tailwind CSS, React Router,
   TanStack Query (server state), Zustand (client state), React Hook Form + Zod (forms/validation),
   Framer Motion, Recharts, Lucide, and `vite-plugin-pwa` (Workbox).
2. **Backend (REST API)** — Flask application factory, Flask-SQLAlchemy, Flask-Migrate (Alembic),
   Pydantic v2 settings, PyJWT for Supabase access-token verification, structured logging via structlog,
   with Supabase and Groq SDKs available for service-layer integration.

All API endpoints are versioned under `/api/v1`.

## Backend layers

```
HTTP request
  → middleware/request_context.py   (request ID, structured access log)
  → api/v1.py → modules/<feature>/routes.py   (thin HTTP layer, Pydantic validation)
  → modules/<feature>/service.py    (business rules, dependency-injected collaborators)
  → modules/<feature>/repository.py (SQLAlchemy queries, session injection)
  → PostgreSQL (Supabase) + external services (Supabase Storage, Groq)
```

- **Composition root:** `app/__init__.py:create_app` constructs services with repositories and
  registers them in `app.extensions`. Route handlers never construct repositories directly.
- **Configuration:** `app/config/settings.py` validates `.env` via Pydantic `BaseSettings`; production
  refuses to start with the development secret or without `DATABASE_URL`.
- **Errors:** `app/common/errors.py` defines an `AppError` hierarchy and registers handlers for
  `AppError`, `HTTPException`, `SQLAlchemyError`, and unexpected exceptions. All errors return a
  consistent JSON envelope with `error.code`, `error.message`, optional `error.details`, and `request_id`.
- **Logging:** `app/extensions/logging.py` configures structlog (JSON by default, console locally);
  `structlog.contextvars` carries `request_id` through the request lifecycle.
- **Migrations:** Alembic revisions live in `backend/migrations/`; `db.create_all()` is intentionally
  not called at startup.

## Authentication & authorization

- **Supabase Auth is the only identity provider**: sign-up, sign-in, email verification, password reset,
  refresh, and sign-out are performed with `@supabase/supabase-js` (PKCE flow). No second password store
  exists in the Flask database.
- `app/common/security.py:decode_supabase_jwt` verifies access tokens via the Supabase **JWKS** endpoint
  (`SUPABASE_URL/auth/v1/.well-known/jwks.json`, asymmetric algorithms), enforcing `exp`, `sub`, `iat`,
  `aud=authenticated`, and issuer. An HS256 fallback using `SUPABASE_JWT_SECRET` is only active when the
  secret is explicitly configured (local development/testing).
- `require_auth`, `require_roles(...)` and `require_permission(...)` (`app/modules/auth/dependencies.py`)
  protect routes, verify the bearer token, load `g.current_user`, and enforce trusted DB authorization.
  Auth endpoints are rate-limited with Flask-Limiter and return standardized `401`/`403` JSON errors.
- `UserService.get_or_create_from_claims` resolves role and permissions from **trusted canonical DB
  records**: `public.profiles` joined to `public.roles` on PostgreSQL (including
  `can_approve_content`, `can_publish_content`, `can_manage_users`, `can_manage_syllabus`, and
  `can_review_ai_lessons`). Self-registered
  identities receive the `student` role from the `handle_new_user` trigger; teacher/admin roles are assigned
  only through trusted DB/admin flows. Token claims (e.g. `app_metadata.role`) are **never** trusted.
  On local SQLite development a `users` table fallback provides role lookup.
- Disabled accounts (`profiles.is_active = false` / `deleted_at` set) are denied with `403 account_disabled`.
- Supabase JWTs are stateless: `/api/v1/auth/logout` acknowledges logout, while actual revocation happens
  in Supabase (`signOut`) and the client clears in-memory/tab session state.
- Supabase **Row Level Security** is enabled on all managed tables; server-side grading/audit/publishing
  operations use the `service_role` key, which is never shipped to the browser.

## Frontend architecture

- **Feature-based modules:** `src/features/<feature>/` contains its own `api/`, `hooks/`, `components/`,
  `pages/`, and `schemas/`. Shared primitives live in `src/components/ui/`.
- **Server state:** TanStack Query with typed services from `src/services/`; 4xx errors are not retried.
- **Client state:** Zustand (`src/stores/authStore.ts`) holds the access token and DB-trusted user in
  memory. `src/lib/supabase.ts` uses a custom storage adapter backed by `sessionStorage` + an in-memory
  fallback (never `localStorage`), with `autoRefreshToken: true` and PKCE, so a tab reload can restore and
  refresh the session without persisting tokens across browser restarts.
- **API client:** `src/services/apiClient.ts` centralizes Axios interceptors for bearer tokens,
  `X-Request-ID`, 401 session clearing, and `AppClientError` normalization (`src/utils/errors.ts`).
  All responses use the `ApiSuccessBody<T>` envelope and the client unwraps `data`.
- **Auth lifecycle:** `AuthProvider` restores the Supabase session on mount, syncs the trusted user via
  `/api/v1/auth/me`, and subscribes to `onAuthStateChange` for sign-in, token refresh, and sign-out.
  Auth pages: `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`.
- **Routing & guards:** `src/routes/ProtectedRoute.tsx` requires a restored session plus DB-backed role
  before rendering role-scoped layouts (`StudentLayout`, `TeacherLayout`, `AdminLayout`).
- **Responsive shell:** `AppShell` provides a fixed sidebar on desktop and an animated drawer on mobile.
- **PWA:** `vite-plugin-pwa` generates the service worker and web app manifest. Workbox precaches
  the application shell; runtime API caching is disabled so authenticated responses are not shared
  through the service-worker cache. Explicit user-scoped offline lesson/progress storage uses
  IndexedDB.

## Data & external integrations

- **PostgreSQL / Supabase:** primary relational store via SQLAlchemy; connection string supplied by
  `DATABASE_URL`. Local development defaults to SQLite so the foundation runs without external services.
- **Official APPSC notifications:** `app/modules/official_syllabus/` validates and stores original PDFs
  in a private Supabase Storage bucket, extracts page text with PyMuPDF and Tesseract OCR fallback,
  classifies the syllabus with Groq, and validates source wording with Pydantic-backed drafts.
  Administrators review drafts, correct page transcriptions and syllabus wording in `/admin/syllabus`;
  critical source mismatches must be corrected before approval creates an immutable version and archives
  the previous active version. Configure `GROQ_API_KEY`, `SUPABASE_URL`,
  `SUPABASE_SERVICE_ROLE_KEY`, and a private `SUPABASE_STORAGE_BUCKET`; install Tesseract on the host
  for scanned pages.
- **Bilingual lessons:** `app/modules/lessons/` builds versioned prompts from an approved syllabus,
  active subject persona, official page text and administrator-approved references. English and Telugu
  are generated in separate Groq calls, parsed against strict Pydantic schemas, then checked for
  syllabus traceability, citations, bilingual section parity, numeric consistency and Telugu depth.
  Generation jobs, versions, token usage and configured cost estimates are persisted. Drafts remain
  unpublished until a teacher assigned to the subject or an administrator verifies the claims,
  approves the lesson and explicitly publishes it. The student endpoint strips quiz answer keys.
  The current worker uses an in-process `ThreadPoolExecutor`; deployments with multiple workers or
  crash-resilient queue requirements should move this executor to a shared task queue.
- **Other Supabase Storage:** lesson materials, question media, and profile images remain planned for
  Phase 3. `SUPABASE_SERVICE_ROLE_KEY` and `GROQ_API_KEY` are server-only.
- **Groq API:** the official syllabus classifier uses `GROQ_SYLLABUS_MODEL`; lesson generation uses
  `GROQ_LESSON_MODEL`, `GROQ_LESSON_MAX_COMPLETION_TOKENS`,
  `LESSON_GENERATION_TIMEOUT_SECONDS`, `LESSON_GENERATION_MAX_ATTEMPTS`,
  `LESSON_GENERATION_RETRY_BASE_SECONDS`, `LESSON_GENERATION_MAX_WORKERS`, and optional
  `GROQ_INPUT_COST_PER_MILLION_USD` / `GROQ_OUTPUT_COST_PER_MILLION_USD` cost rates.
- **Current affairs and doubt assistant:** current-affairs articles use a separate human verification
  workflow; the doubt assistant indexes only published lessons and approved references using
  multilingual FastEmbed vectors and pgvector. See migrations 016–017 and the operational limits
  in [production-readiness.md](./production-readiness.md).

Lesson endpoints are documented with migration 011 in [database.md](./database.md). AI output is
never itself proof of factual accuracy: every generated version must receive human source review.

## Testing strategy

- Backend: `pytest` with in-memory SQLite, JWT fixtures, health and auth route tests, coverage via `pytest-cov`.
- Frontend: `vitest` + Testing Library + jsdom; error normalization, UI states, and protected-route tests.
- Linting/types: `ruff` + `mypy --strict` for Python; ESLint strict type-checked + `tsc -b` for TypeScript;
  Prettier for formatting.

## Phase roadmap

| Phase | Scope |
| --- | --- |
| 1 (done) | Project initialization, config, versioned API, logging, errors, health, protected routes, role layouts, tests |
| 2 (done) | Supabase Auth UI + RBAC, RLS policies, canonical PostgreSQL schema; next: syllabus, subjects, teachers, scheduling, users/admin CRUD |
| 3 (in progress) | Bilingual Groq lesson generation, syllabus traceability and human review; classroom, quizzes and examinations remain |
| 4 | Analytics dashboards, spaced-repetition revision, current affairs, admin tooling, CI/CD |
