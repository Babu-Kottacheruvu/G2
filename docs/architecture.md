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

- Supabase Auth issues JWTs (HS256 signed with `SUPABASE_JWT_SECRET`, `aud=authenticated`).
- `app/common/security.py:decode_supabase_jwt` verifies signature, expiry, audience, and `sub`.
- `require_auth` (`app/modules/auth/dependencies.py`) protects routes and attaches claims to `g.auth_claims`.
- `UserService.get_or_create_from_claims` synchronizes the Supabase identity into the local `users` table.
- Roles (`student`, `teacher`, `admin`) are taken from server-controlled `app_metadata.role`, never from
  client-provided payloads.
- Supabase **Row Level Security** should be enabled on all user-owned tables; server-side admin
  operations use `SUPABASE_SERVICE_ROLE_KEY`, which is never shipped to the browser.

## Frontend architecture

- **Feature-based modules:** `src/features/<feature>/` contains its own `api/`, `hooks/`, `components/`,
  `pages/`, and `schemas/`. Shared primitives live in `src/components/ui/`.
- **Server state:** TanStack Query with typed services from `src/services/`; 4xx errors are not retried.
- **Client state:** Zustand (`src/stores/authStore.ts`) holds the in-session access token and current user.
- **API client:** `src/services/apiClient.ts` centralizes Axios interceptors for bearer tokens,
  `X-Request-ID`, 401 session clearing, and `AppClientError` normalization (`src/utils/errors.ts`).
  All responses use the `ApiSuccessBody<T>` envelope and the client unwraps `data`.
- **Routing & guards:** `src/routes/ProtectedRoute.tsx` verifies the session via `/api/v1/auth/me`
  before rendering role-scoped layouts (`StudentLayout`, `TeacherLayout`, `AdminLayout`).
- **Responsive shell:** `AppShell` provides a fixed sidebar on desktop and an animated drawer on mobile.
- **PWA:** `vite-plugin-pwa` generates the service worker and web app manifest; API calls use
  `NetworkFirst` caching. Only public environment variables (`VITE_*`) are exposed to the browser.

## Data & external integrations

- **PostgreSQL / Supabase:** primary relational store via SQLAlchemy; connection string supplied by
  `DATABASE_URL`. Local development defaults to SQLite so the foundation runs without external services.
- **Supabase Storage:** planned for lesson materials, question media, and profile images (Phase 3).
- **Groq API:** planned under `app/modules/ai_engine/` with service-layer isolation and timeouts (Phase 3).
  `GROQ_API_KEY` is server-only.

## Testing strategy

- Backend: `pytest` with in-memory SQLite, JWT fixtures, health and auth route tests, coverage via `pytest-cov`.
- Frontend: `vitest` + Testing Library + jsdom; error normalization, UI states, and protected-route tests.
- Linting/types: `ruff` + `mypy --strict` for Python; ESLint strict type-checked + `tsc -b` for TypeScript;
  Prettier for formatting.

## Phase roadmap

| Phase | Scope |
| --- | --- |
| 1 (done) | Project initialization, config, versioned API, logging, errors, health, protected routes, role layouts, tests |
| 2 | Supabase Auth UI, RLS policies, syllabus, subjects, teachers, scheduling, users/admin CRUD |
| 3 | Lessons, classroom, quizzes, examinations, Groq AI engine, Supabase Storage |
| 4 | Analytics dashboards, spaced-repetition revision, current affairs, admin tooling, CI/CD |
