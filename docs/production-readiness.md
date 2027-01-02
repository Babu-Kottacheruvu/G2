# Production Readiness Review

**Decision: NOT READY.** Source-level fixes and local suites pass, but production PostgreSQL/RLS,
external integrations, end-to-end workflows, backup/restore, and hosting configuration have not
been verified. Do not treat this report as a production deployment approval.

## Integration matrix

| Area | Evidence in this checkout | Status / remaining verification |
|---|---|---|
| Google/password authentication and RBAC | `tests/test_auth.py` covers application-token verification, Google identity linking and nonce replay rejection, email verification, password recovery with session revocation, trusted roles, and throttling | Local tests pass; live Google client and SMTP delivery are not configured or exercised |
| Notification upload and syllabus extraction | `tests/test_official_syllabus.py` covers upload validation, private-storage abstraction, embedded-text extraction, unreadable image-only pages, citations, revision and approval | Unit/service tests pass; live private bucket policy unverified |
| Syllabus versioning and teacher/schedule rules | `tests/test_official_syllabus.py`, `tests/test_scheduling.py` | Unit tests pass; PostgreSQL exclusion/RLS integration skipped |
| Lessons, bilingual validation, approval, classroom and quiz unlock | `tests/test_lessons.py` | Local tests pass with test doubles; live Groq behavior unverified |
| Question bank, grading, negative marking, cumulative assessment and snapshots | `tests/test_quizzes.py` | Local service tests pass; PostgreSQL privileges and historical data integration skipped |
| Analytics and revision | `tests/test_revision.py` | Local tests pass; production query/load characteristics unmeasured |
| Current affairs | `tests/test_doubt_current_affairs.py` | Workflow, citation, role, and full-answer submission checks pass; migration 017 must be applied and verified on PostgreSQL |
| Doubt assistant | `tests/test_doubt_current_affairs.py` | Fake-embedding and no-context behavior pass; live FastEmbed download, Groq and pgvector search unverified |
| PWA shell and offline storage | `frontend/vite.config.ts`, `frontend/src/pwa/offlineStore.ts` | Production build passes; browser-level install/offline/account-switch flows were not verified |
| Push notifications | No push-subscription, delivery, or preference API/service found in this checkout | Not implemented; do not advertise push reminders as available |
| Student, teacher and admin E2E flows | No project Playwright configuration or E2E tests found | Not verified; the attempted local browser smoke test failed because the browser target crashed |

## Security finding and remediation

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | [016_doubt_assistant_current_affairs.sql](../backend/db/migrations/016_doubt_assistant_current_affairs.sql), [routes.py](../backend/app/modules/current_affairs/routes.py), [service.py](../backend/app/modules/current_affairs/service.py) | 75–96; 229–232; 416–445 | Authenticated students could query answer-bearing MCQ rows directly; an empty submission returned every answer. Fixed in source by requiring a complete non-empty quiz submission and adding migration 017 to revoke direct client-role table access. | 10/10 |
| 2 | 🟡 MEDIUM | [service.py](../backend/app/modules/auth/service.py) | 105–141; 180–196 | A verified Google ID token could be replayed to create additional sessions, and a password reset did not invalidate already-issued sessions. Added one-use, five-minute nonce challenges and reset-time session revocation; regressions cover token replay and old-session rejection. | 9/10 |

**Deployment caveat:** until migration 017 is applied to each target database, direct database
access remains possible under the old grants. The migration is additive and does not rewrite
student records. Verify grants using a non-admin authenticated Supabase session after staging
application.

Issue record:

| ID | Affected module | Severity | Reproduction / root cause | Fix and regression test | State |
|---|---|---|---|---|---|
| SEC-CA-001 | Current-affairs quiz | MEDIUM | As a student, query `current_affair_mcqs` directly or POST `{ "answers": {} }` to `/api/v1/current-affairs/{id}/quiz`; the table had authenticated SELECT and grading iterated all questions regardless of submitted answers. | Migration 017 revokes client table access; service rejects empty/incomplete submissions. `test_current_affairs_requires_verified_source_and_preserves_versions` asserts empty submission rejection and full grading. | Source fixed; database fix pending migration application and RLS verification. |
| SEC-AUTH-001 | Google/password authentication | MEDIUM | Replay a previously accepted Google ID token at `/api/v1/auth/google`; tokens were signature-checked but not bound to a one-time sign-in challenge. Password reset also left existing sessions active until expiry. | Added short-lived one-use nonce challenges persisted as digests, and password reset now revokes all active sessions. `test_google_login_links_verified_google_account_and_keeps_database_role` rejects replay; `test_email_auth_verification_password_reset_and_session_revocation` rejects the old session. | Fixed in source and local regression tests; production database migration and live Google verification pending. |
| OPS-PG-001 | PostgreSQL/RLS integration | HIGH launch blocker | Run the DB tests without `TEST_DATABASE_URL`; 22 cases skip because no isolated PostgreSQL target is configured. | No code fix can substitute for an isolated database. Provision staging/test PostgreSQL, apply migrations, then run `pytest`. | Open; no production DB was contacted. |
| FEAT-PUSH-001 | Notifications | MEDIUM | Search for push subscription, preference, and delivery APIs/services; none are present. | Not implemented; add backend subscription/delivery and student preference flows plus provider-backed tests before promising push reminders. | Open. |
| QA-E2E-001 | Student/teacher/admin workflows | HIGH launch blocker | No project Playwright suite/config exists; the attempted local browser smoke failed before page creation because Chromium crashed. | Configure isolated test identities/data and browser CI, then verify full role workflows, PWA offline/update, and quiz flows. | Open. |

Other launch blockers below are verification gaps or missing capabilities, not confirmed
security vulnerabilities; they remain explicitly open rather than being marked fixed.

Security-review gaps that require environment access:

- Confirm the notification bucket is private and its storage policies deny public reads.
- Verify HTTPS, HSTS/security headers at the hosting edge, production CORS allowlist, and live
  Google client audience/origins, SMTP delivery, and application signing-key rotation.
- Verify production logs contain no tokens, answer keys, private student data, or signed URLs.
- Confirm service-role credentials exist only in backend secret storage.

## Test execution record

| Command | Result |
|---|---|
| `cd backend; python -m pytest -q` | 69 passed, 22 skipped after native-text-only extraction and schedule cutoff updates; PostgreSQL/RLS tests skipped because `TEST_DATABASE_URL` was not configured |
| `cd backend; python -m ruff check app/modules/auth app/modules/users/service.py tests/test_auth.py` | Passed |
| `cd backend; python -m flask --app run db upgrade` with isolated SQLite | Passed through revision `9e82b06d4d11`; verified all four local auth tables, then removed the temporary DB |
| `cd frontend; npm test -- --run` | 43 passed (16 files) |
| `cd frontend; npm run typecheck` | Passed |
| `cd frontend; npm run build` | Passed; main minified JS chunk is 538.46 kB and charts chunk is 407.45 kB |
| `cd frontend; npx eslint` on changed auth files | Passed |
| `git diff --check` | Passed |
| `cd frontend; npm run lint` | Fails with 76 errors and 1 warning in the repository-wide lint run; changed current-affairs and doubt-assistant directories pass targeted ESLint |
| Playwright smoke/E2E | Not passed: Chromium target crashed before creating a page; no authenticated test data or Playwright project suite is configured |

No Supabase migration was run, no production/staging data was changed, and no live Groq request,
model download, push delivery, or concurrent-load test was made.

## Performance and availability

- The latest frontend production build emitted a 538.46 kB main JavaScript chunk and a 407.45 kB
  charts chunk (minified, before gzip). Route-level lazy loading and browser performance measurements
  remain outstanding.
- No database explain plans, representative large-syllabus/question-bank benchmark, concurrent quiz
  submission test, mobile Lighthouse run, or AI job saturation test was performed.
- Lesson generation uses an in-process `ThreadPoolExecutor`; it is not a shared durable queue across
  multiple backend instances.

## Deployment and recovery checklist

1. Create isolated staging and production Supabase projects, private storage buckets, and separate
   credentials. Never reuse production records for tests.
2. Set backend secrets from [backend/.env.example](../backend/.env.example); use the production
   frontend origin in `CORS_ORIGINS`. Frontend build-time variables must be public-only `VITE_*`
   values; never provide the service-role key or Groq key to Vercel.
3. Before a migration, take and retain a Supabase/PostgreSQL backup and verify a restore to an
   isolated database. This repository has no tested automated backup/restore job.
4. Apply migrations with `python -m db.run_migrations` against staging first. Verify schema ledger,
   RLS, answer-key grants, storage policies and critical business constraints using non-admin test
   identities. Do not apply to production until all checks pass.
5. Configure the backend host with HTTPS, production CORS, secrets, health/readiness probes,
   structured logs, error monitoring, and an external durable job queue before scaling lesson
   generation horizontally. No Render deployment manifest or CI deployment/rollback workflow is
   present in this checkout.
6. Deploy the Vercel frontend against staging; verify student/teacher/admin role routes and the
   offline shell. Deploy backend and frontend with a recorded release identifier and a rollback
   target. Roll back application releases before considering schema reversal; migration 017 should
   be rolled forward, not relaxed to restore student answer-key reads.
7. Promote only after database restore, auth/RLS isolation, quiz grading, current-affairs feedback,
   and complete student/teacher/admin E2E workflows pass.

## Known limitations and launch blockers

- 22 PostgreSQL/RLS integration cases were skipped without `TEST_DATABASE_URL`; migrations 017 and
  018 have not been executed against PostgreSQL.
- End-to-end student, teacher and admin flows, PWA install/update/offline behavior, and mobile
  usability are not verified.
- Push notification subscriptions, preferences, and delivery are not implemented.
- Live Google OAuth, SMTP, Supabase Storage, Groq, FastEmbed/pgvector, deployment secrets, monitoring, and backup
  restoration remain unverified.
- No measured concurrency or latency targets, production load report, or completed route
  code-splitting work exists.
- Full-repository ESLint currently fails; feature-specific changed directories pass lint.

**Launch checklist result:** blocked. Resolve the verification gaps above in staging before production
authorization.
