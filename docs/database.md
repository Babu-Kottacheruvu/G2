# Group2 Academy AI — Database Design & Setup

Canonical schema for Supabase PostgreSQL 15+ (validated on PostgreSQL 18).
Migrations live in `backend/db/migrations/` and are applied transactionally by
`backend/db/run_migrations.py` (separate from Flask-Migrate's local SQLite dev migrations).
The runner loads `backend/.env`; an already-set process `DATABASE_URL` takes precedence.

## Entity Relationship Diagram

Mermaid source: [`docs/erd.mmd`](./erd.mmd).

```mermaid
erDiagram
    ROLES ||--o{ PROFILES : "role_id"
    PROFILES ||--o{ NOTIFICATIONS : "recipient_id"
    NOTIFICATIONS ||--o{ NOTIFICATION_SYLLABUS_VERSIONS : "notification_id"
    SYLLABUS_VERSIONS ||--o{ NOTIFICATION_SYLLABUS_VERSIONS : "syllabus_version_id"
    SYLLABUS_VERSIONS ||--o{ SUBJECTS : "syllabus_version_id"
    SUBJECTS ||--o{ SYLLABUS_UNITS : "subject_id"
    SYLLABUS_UNITS ||--o{ SYLLABUS_TOPICS : "unit_id"
    PROFILES ||--o| TEACHERS : "id"
    TEACHERS ||--o{ TEACHER_ASSIGNMENTS : "teacher_id"
    SUBJECTS ||--o{ TEACHER_ASSIGNMENTS : "subject_id"
    SYLLABUS_TOPICS ||--o{ LESSONS : "syllabus_topic_id (required)"
    LESSONS ||--o{ LESSON_SECTIONS : "lesson_id (en/te)"
    LESSONS ||--o{ LESSON_REFERENCES : "lesson_id"
    PROFILES ||--o{ LESSON_PROGRESS : "profile_id"
    LESSONS ||--o{ LESSON_PROGRESS : "lesson_id"
    LESSONS ||--o{ LESSON_SCHEDULES : "lesson_id"
    SUBJECTS ||--o{ QUIZZES : "subject_id"
    QUIZZES ||--o{ QUESTIONS : "quiz_id"
    QUESTIONS ||--o{ QUESTION_OPTIONS : "question_id (is_correct protected)"
    QUESTIONS ||--|| QUESTION_EXPLANATIONS : "question_id (answer_key protected)"
    QUIZZES ||--o{ QUIZ_ATTEMPTS : "quiz_id"
    PROFILES ||--o{ QUIZ_ATTEMPTS : "profile_id"
    QUIZ_ATTEMPTS ||--o{ STUDENT_ANSWERS : "quiz_attempt_id"
    SYLLABUS_VERSIONS ||--o{ MOCK_EXAMS : "syllabus_version_id"
    MOCK_EXAMS ||--o{ MOCK_EXAM_SECTIONS : "mock_exam_id"
    SYLLABUS_VERSIONS ||--o{ ASSESSMENT_DEFINITIONS : "syllabus_version_id"
    SYLLABUS_VERSIONS ||--o{ ASSESSMENT_QUESTION_VERSIONS : "syllabus_version_id"
    ASSESSMENT_DEFINITIONS ||--o{ ASSESSMENT_ATTEMPTS : "assessment_id"
    PROFILES ||--o{ ASSESSMENT_ATTEMPTS : "profile_id"
    ASSESSMENT_ATTEMPTS ||--o{ ASSESSMENT_ATTEMPT_ITEMS : "attempt_id"
    ASSESSMENT_QUESTION_VERSIONS ||--o{ ASSESSMENT_ATTEMPT_ITEMS : "question_version_id"
    PROFILES ||--o{ REVISION_TASKS : "profile_id"
    PROFILES ||--o{ BOOKMARKS : "profile_id"
    PROFILES ||--o{ CONTENT_REVIEWS : "reviewer_id"
    PROFILES ||--o{ AUDIT_LOGS : "actor_id"
```

## Table Inventory (31 feature tables + 1 join table; authentication tables are separate)

| # | Table | Purpose | Soft delete |
| --- | --- | --- | --- |
| 1 | `profiles` | Application identity profile; role, language, contact details | Yes |
| 2 | `roles` | `student` / `teacher` / `admin` + permission flags | No |
| 3 | `notifications` | Per-recipient announcements | No |
| + | `notification_syllabus_versions` | M:N notification → syllabus versions | No |
| 4 | `syllabus_versions` | Exam-year versioned syllabus; one `is_current` | No |
| 5 | `subjects` | Subjects within a syllabus version | Yes |
| 6 | `syllabus_units` | Units within a subject | Yes |
| 7 | `syllabus_topics` | Topics within a unit (approved version only) | Yes |
| 8 | `teachers` | Faculty profile extending `profiles` | No |
| 9 | `teacher_assignments` | Teacher → subject × cohort × academic year | No |
| 10 | `lesson_schedules` | Sessions per cohort/learning path with 1-class-per-day rule | No |
| 11 | `lessons` | Bilingual lessons mapped to a syllabus topic | Yes |
| 12 | `lesson_sections` | Per-language (`en`, `te`) ordered sections | No |
| 13 | `lesson_references` | Books, gazettes, links | No |
| 14 | `lesson_progress` | Per-profile lesson/section progress | No |
| 15 | `quizzes` | Draft → published quizzes | Yes |
| 16 | `questions` | Quiz questions (bilingual prompts) | Yes |
| 17 | `question_options` | Options; `is_correct` protected from client SELECT | No |
| 18 | `question_explanations` | `answer_key` + explanation; key protected | No |
| 19 | `quiz_attempts` | Attempts; scores/grading locked for clients | No |
| 20 | `student_answers` | Selected options; `is_correct`/`marks_awarded` server-only | No |
| 21 | `mock_exams` | Full/length mock exams | Yes |
| 22 | `mock_exam_sections` | Exam sections | No |
| 23 | `revision_tasks` | Spaced-repetition queue | No |
| 24 | `bookmarks` | Polymorphic per-user bookmarks | No |
| 25 | `current_affairs` | Bilingual dated current-affairs feed and editorial workflow | Yes |
| 26 | `content_reviews` | Approval decisions / review history | No |
| 27 | `audit_logs` | Append-only actor/action trail | No |
| 28 | `assessment_definitions` | Configurable draft/published assessment scopes and marking rules | No |
| 29 | `assessment_question_versions` | Immutable bilingual question versions and review provenance | No |
| 30 | `assessment_attempts` | Owned timed attempts with immutable settings and result snapshots | No |
| 31 | `assessment_attempt_items` | Attempt question snapshots, student responses, and review flags | No |

All tables use UUID primary keys (`gen_random_uuid()`) and `timestamptz` `created_at` /
`updated_at` maintained by `public.set_updated_at()`.

Migration 018 adds four backend-private authentication tables: `auth_accounts` stores password hashes
and Google subject links; `auth_action_tokens` stores only digests of single-use verification/recovery
tokens; `auth_sessions` records expiring and revocable application sessions; and
`auth_login_challenges` stores single-use, short-lived Google sign-in nonce digests. Their identity IDs map to
`profiles.id` on PostgreSQL or the local `users.identity_id` fallback. They deliberately have no grants
for `anon` or `authenticated`.

## Key Database Guarantees

- **Notification → many syllabus versions**: `notification_syllabus_versions` M:N join.
- **Approved syllabus enforcement**: `trg_topics_require_approved_version` rejects topics whose
  `syllabus_version_id` is not `approved` (SQLSTATE `23514`).
- **Every lesson maps to at least one topic**: `syllabus_topic_id NOT NULL` plus composite FKs
  `(subject_id, syllabus_topic_id)` and `(syllabus_version_id, subject_id)`.
- **Telugu + English**: `lessons.language`, `lesson_sections.language_code CHECK (en|te)`,
  bilingual `*_te` columns across content tables.
- **One class per day per learning path**: `lesson_schedules` has a partial GiST
  `EXCLUDE USING gist (learning_path WITH =, cohort WITH =, scheduled_date WITH =)
  WHERE (status <> 'cancelled')`. Different cohorts can each have a session on the same day;
  cancelled sessions do not block rescheduling. `btree_gist` is enabled for equality operators.
- **Quiz chain**: `quizzes → questions → question_options / question_explanations`,
  `quizzes → quiz_attempts → student_answers`, with uniqueness on
  `(quiz_id, profile_id, attempt_number)` and `(quiz_attempt_id, question_id)`.
- **Assessment chain**: immutable `assessment_question_versions` are selected into owned
  `assessment_attempts → assessment_attempt_items` snapshots. Grading keys are held in the
  service-only tables and are returned to students only after submission.

## Index Strategy

| Pattern | Index | Purpose |
| --- | --- | --- |
| Published content | partial `WHERE status='published' AND deleted_at IS NULL` on `lessons`, `quizzes`, `current_affairs`, `mock_exams` | Small, hot student-facing feeds |
| Hierarchy navigation | `(subject_id, display_order)`, `(unit_id, topic_number)`, `(syllabus_version_id, id)` | Syllabus tree reads |
| Learner dashboards | `(profile_id, status, due_at)`, `(profile_id, status, updated_at DESC)`, `(profile_id, created_at DESC)` | Progress, revision, notifications |
| Unread notifications | partial `WHERE NOT is_read` on `notifications(recipient_id)` | Inbox badge queries |
| Schedule calendar | `(scheduled_date, start_time)`, `(teacher_id, scheduled_date)` + GiST exclusion | Daily timetable |
| Attempt history | `(profile_id, started_at DESC)`, `(quiz_id, status)` | Attempt listings |
| Assessment pool and attempts | `(syllabus_version_id, topic_node_id, verification_status)`,
  `(profile_id, created_at DESC)`, `(attempt_id, position)` | Verified question selection and review |
| Audit trail | `(occurred_at DESC)`, `(actor_id, occurred_at DESC)`, `(entity_type, entity_id)` | Compliance lookups |
| Full-text/tag search | GIN on `teachers.specialties`, `current_affairs.tags`; `lower(email)` on `profiles` | Search & dedupe |
| Uniqueness | UUID/unique constraints on codes, `(quiz_id, question_number)`, `(lesson_id, language_code, section_number)`, etc. | Integrity + upserts |

Foreign keys use `ON DELETE CASCADE` for owned child rows, `RESTRICT` for syllabus-referenced
entities, and `SET NULL` for optional teacher references.

## Row Level Security & Column Protection

RLS is enabled on **every** managed feature table. Existing policies remain for any explicitly
authorized Supabase database clients and derive identity from Supabase's `auth.uid()` and the
server-controlled `profiles.role_id → roles` row. The application frontend no longer uses Supabase
Auth or connects directly to the database; its requests are authorized by Flask's application-issued
JWT and trusted role/profile lookup. Keep all database and service-role credentials backend-only.

| Role | Access |
| --- | --- |
| `anon` | No table privileges (public shell only) |
| `student` | Own profile; published lessons/sections/references; published questions/options/explanations **without** `is_correct`/`answer_key`; own `lesson_progress`, `quiz_attempts` (non-grading columns), `student_answers`, `revision_tasks`, `bookmarks`, `notifications` |
| `teacher` | Assigned subjects through `teacher_assignments`; active teacher directory; create/update **draft** lessons, sections, references, quizzes, questions, options, explanations and schedules only within active assignments; **cannot publish or approve** |
| `admin` (`can_*` role flags) | Manage syllabus versions/subjects/units/topics, teacher assignments, profiles, approvals (`content_reviews`), publishing and all content |
| `service_role` | `BYPASSRLS` + all privileges; used **only** by the Flask API for grading, publishing, approvals and append-only `audit_logs` writes |

**Column-level protection (migration 008)**:
- `question_options.is_correct` and `question_explanations.answer_key` have no `SELECT` grant
  for `authenticated`. `public.student_question_options` and
  `public.student_question_explanations` (`security_invoker=true`) expose safe columns only.
- `quiz_attempts.score / max_score / percentage / is_passed / grading_locked` and
  `student_answers.is_correct / marks_awarded` have no `INSERT`/`UPDATE` grant for
  `authenticated` — Flask grades via `service_role`.
- `teachers.hourly_rate` and `teachers.availability` are not selectable by client roles.
- `audit_logs` is SELECT-only for authenticated admins; inserts use `service_role`.
- `current_affair_mcqs` answer keys are available to the trusted Flask database role only
  (migration 017); students receive answer-free questions through the API and grading feedback
  only after a complete practice-quiz submission.

Flask verifies Google ID tokens via Google's JWKS and a database-backed one-time nonce, then issues its own 12-hour HS256 app sessions using
`SECRET_KEY`; session IDs are checked against `auth_sessions` and revoked on logout. Email/password
hashes are stored only in `auth_accounts`. Migration 018 removes the old `profiles.id → auth.users.id`
foreign key and Supabase signup trigger without deleting existing profile rows. Existing users can link
with a verified Google email or use email recovery to set a new password; old Supabase password hashes
are not exportable and are not migrated.
`SUPABASE_SERVICE_ROLE_KEY` must never appear in `frontend/`.

## Migrations & Seed Data

Apply to Supabase (using your Supabase DB connection string):

```powershell
cd backend
$env:DATABASE_URL = "postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres"
.venv\Scripts\python -m db.run_migrations
```

The runner tracks applied files in `public.schema_migrations` and executes each file in its
own transaction.

Migration order:
1. `001_extensions_and_common.sql` — `pgcrypto`, `btree_gist`, `auth.uid()` shim, `set_updated_at()`
2. `002_core_identity.sql` — `roles`, `profiles`, `notifications`, signup trigger
3. `003_syllabus.sql` — syllabus hierarchy, notification join, approved-version trigger
4. `004_teaching_and_lessons.sql` — teachers, assignments, lessons, sections, progress, schedules
5. `005_assessments.sql` — quizzes, protected answer keys, attempts/answers, mock exams
6. `006_engagement_and_content.sql` — revision, bookmarks, current affairs, reviews, audit logs
7. `007_rls_policies.sql` — `SECURITY DEFINER` helpers, RLS enablement, policies
8. `008_grants_and_security.sql` — least-privilege grants and safe student-facing views
9. `009_official_notification_extraction.sql` — private notification metadata, page extraction,
   editable syllabus drafts, warnings, approved version snapshots, and canonical stage/paper/subtopic
   provenance; draft access is restricted to syllabus administrators.
10. `010_teacher_syllabus_scheduling.sql` — fictional bilingual AI teacher personas, syllabus-topic
    prerequisites, schedule drafts and revisions, topic-backed class entries, student completion
    tracking, row-level security, and the one-active-class-per-day constraint (drafts do not reserve
    student-facing dates).
11. `011_bilingual_lesson_generation.sql` — administrator-approved reference materials, durable
    generation jobs, versioned bilingual lesson drafts, token/cost tracking, review permission, and
    explicit approval/publication status constraints.
12. `012_classroom_verified_progress.sql` — per-student reviewed/completed lesson sections,
    explicit completion confirmation, lesson/section bookmarks, important sections, and personal notes.
13. `013_quiz_mock_assessment_system.sql` — versioned question-bank items and source provenance,
    human verification state, configurable assessment definitions, immutable attempt snapshots,
    server-only answer keys, and idempotent submission records.
14. `014_student_dashboard_revision.sql` — student-owned revision schedules, server-timed review
    history, due reminders, and uniqueness preventing duplicate active topic reviews.
15. `015_admin_teacher_portals.sql` — admin and teacher portal records, permissions, audit events,
    and application settings.
16. `016_doubt_assistant_current_affairs.sql` — pgvector knowledge chunks, private doubt conversations,
    bilingual current-affairs sources, MCQs, editorial versions, and RLS.
17. `017_current_affairs_quiz_answer_isolation.sql` — removes direct client-role access to
    answer-bearing current-affairs MCQ rows.
18. `018_google_and_password_auth.sql` — detaches profile identity from `auth.users`, removes its signup
    trigger, and creates backend-only account, one-time email-action, revocable-session, and Google
    login-challenge tables.

Migration 009 adds the versioned official-notification workflow. Create the configured Supabase
Storage bucket (default `official-notifications`) as **private** before uploading documents; the
Flask API accesses it using the server-only service-role key.

Migration 010 adds syllabus-aware scheduling. Admins create an active fictional AI teacher persona
for each assigned subject, then preview a schedule using the active approved syllabus version and
exam/start dates. The planner includes every topic and subtopic, respects prerequisites and blocked
dates, and reports unscheduled topics rather than omitting them. It reserves the five calendar days
before the exam for revision and mock activities; therefore the latest teaching date is exam date
minus six calendar days. A draft is not student-visible; publishing
revalidates feasibility and atomically archives any replaced plan. Student completion is tracked per
profile and scheduled topic. The teaching-context endpoint carries official wording and mandatory
English/Telugu, recap, and quiz guidance to downstream lesson generation.

Scheduling endpoints:

- `GET/POST /api/v1/admin/teachers` and `PUT /api/v1/admin/teachers/{id}` manage fictional personas.
- `PUT /api/v1/admin/scheduling/versions/{version_id}/topics/{topic_id}/dependencies` updates
  prerequisites.
- `POST /api/v1/admin/scheduling/preview` creates a draft and returns feasibility/conflicts.
- `GET /api/v1/admin/scheduling/plans` and `/plans/{id}` inspect current and historical plans.
- `POST /api/v1/admin/scheduling/plans/{id}/recalculate` refreshes a draft;
  `POST /api/v1/admin/scheduling/plans/{id}/publish` publishes only a feasible plan.
- `GET /api/v1/scheduling/me/calendar` returns student classes and topic coverage;
  `PUT /api/v1/scheduling/me/calendar/{entry_id}/completion` records progress.
- `GET /api/v1/scheduling/classes/{entry_id}/teaching-context` returns a teacher persona,
  official topic/subtopic clauses, and required teaching instructions.

Migration 011 adds the bilingual lesson workflow. Administrators create and approve reference text
before it can be used as factual context. Staff generate a lesson for a topic in the approved syllabus;
teachers can only select personas and review lessons for currently assigned subjects. The service
generates English and Telugu separately, validates the Pydantic response, checks subtopic coverage,
source IDs/pages, section parity, numeric consistency and minimum Telugu depth, and stores each output
as a new version. Quality checks do not prove factual correctness. A teacher or administrator must
verify claims against the cited source pages, then explicitly approve and publish; only published
current lessons are returned to students, without quiz correct answers or explanations.

Lesson endpoints:

- `POST /api/v1/admin/lessons/references` creates an unapproved source; `GET
  /api/v1/admin/lessons/references` lists sources (teachers see approved sources only); admins approve
  via `POST /api/v1/admin/lessons/references/{id}/approve`.
- `GET /api/v1/admin/lessons/teacher-personas` returns active personas (teachers see only assigned
  subjects).
- `POST /api/v1/admin/lessons/generations` starts a lesson job; poll
  `GET /api/v1/admin/lessons/generations/{job_id}` for progress and the resulting draft.
- `GET /api/v1/admin/lessons` lists reviewable versions; `GET/PUT
  /api/v1/admin/lessons/{lesson_id}` reads or edits a draft.
- `POST /api/v1/admin/lessons/{lesson_id}/approve` and `/reject` record human decisions;
  `POST /api/v1/admin/lessons/{lesson_id}/publish` publishes only an approved version and archives
  the previously current version for that topic.
- `GET /api/v1/lessons/active?syllabus_version_id=…&topic_id=…` returns the current
  published lesson without answer-key fields.

Generation currently runs through a process-local `ThreadPoolExecutor`. It persists job state and
can requeue stale jobs when polled, but is not a shared/durable queue across application workers.
PostgreSQL integration and RLS behavior require a configured `TEST_DATABASE_URL`.

The classroom endpoints use the current published learning plan and active approved syllabus version.
Scheduled topics unlock in order, on or after their scheduled date, and only when a current published
lesson exists. Students explicitly mark each required section reviewed and completed, then confirm
lesson completion; scroll position is never used as completion evidence. The older calendar completion
toggle cannot mark topics complete. The quiz endpoint is unavailable until this completion workflow
succeeds. The classroom progress API also stores bookmarks, important-section markers and personal
notes per student.

Classroom endpoints:

- `GET /api/v1/lessons/classroom` lists scheduled topic classes and their locked/completed state.
- `GET /api/v1/lessons/classroom/{schedule_entry_id}?language=en|te` returns the unlocked published
  lesson and saved student progress.
- `PUT /api/v1/lessons/classroom/{schedule_entry_id}/progress` saves explicit reviewed/completed
  section declarations, bookmarks, important sections and notes.
- `POST /api/v1/lessons/classroom/{schedule_entry_id}/complete` requires all required sections and
  explicit `{ "confirmed": true }`; this unlocks its quiz.
- `GET/POST /api/v1/lessons/classroom/{schedule_entry_id}/quiz` reads a quiz after completion and
  submits answers for server-side scoring.

Migration 013 adds the reviewed assessment workflow alongside the legacy quiz tables from migration
005. Questions are immutable versions with stable IDs; only the current, human-verified version can
enter a published assessment. AI-generated questions remain pending review. Each attempt stores the
original question and marking-rule snapshots, keeps answers server-side until submission, and is
graded by the Flask service. Mark values and negative-marking fractions are assessment settings and
must be supplied from a verified examination pattern; migration 013 seeds no exam rules or questions.
Cumulative assessments use configurable completed-topic bands and select only questions from topics
the student has explicitly completed in the active syllabus version.

Assessment endpoints:

- `GET/POST /api/v1/admin/question-bank/questions` lists and creates drafts;
  `PUT /api/v1/admin/question-bank/questions/{stable_id}` creates a new question version.
- `POST /api/v1/admin/question-bank/questions/generate` creates an AI draft grounded in approved
  lesson references; `POST /api/v1/admin/question-bank/questions/{stable_id}/review` records
  administrator verification or rejection.
- `GET/POST /api/v1/admin/assessments` lists or creates assessment definitions;
  `POST /api/v1/admin/assessments/{id}/publish` requires enough verified questions.
- `GET /api/v1/assessments` lists published assessments; `POST
  /api/v1/assessments/{id}/attempts` starts or resumes an idempotent attempt.
- `GET /api/v1/assessments/attempts` and `/attempts/{id}` return owned attempt state;
  `PUT /api/v1/assessments/attempts/{id}/answers` saves responses and review flags;
  `POST /api/v1/assessments/attempts/{id}/submit` grades on the server.
- `GET /api/v1/assessments/analytics` returns topic/subject performance and attempt history.

Student learning endpoints:

- `GET /api/v1/learning/dashboard` and `GET /api/v1/learning/analytics` calculate syllabus coverage,
  completed/pending topics, subject and topic accuracy, assessment scores, mock results, study time,
  and trends from the authenticated student's saved records.
- `POST /api/v1/learning/revision/sync` creates first reviews for confirmed topic completions and
  updates pending priorities using quiz evidence, time since review, syllabus metadata, and the exam
  date. A partial unique index prevents duplicate pending reviews per student/topic.
- `POST /api/v1/learning/revision/tasks/{id}/start` and `/complete` record server-timed review
  duration and history. The next interval follows 1/3/7/14/30 days, adjusted by performance and
  scheduled before the exam. Student task/history/reminder queries are filtered by profile ID.
- Weak-area status is derived from completed attempts only. Areas below configured evidence counts
  remain insufficient-data rather than being classified as weak.

**Demonstration seed** (`backend/db/seeds/001_demo_seed.sql`) contains clearly identified
`9a000000-*` demo UUIDs (admin/teacher/student profiles, one approved syllabus, two subjects,
one topic-bearing lesson in English + Telugu, one published quiz with option key, a mock exam,
a notification and a current-affair entry). Never apply it to production:

```powershell
.venv\Scripts\python -m db.run_migrations --demo-seed
```

## Flask SQLAlchemy Models

`backend/app/db_models/` contains 28 typed ORM models mirroring the canonical schema on an
isolated `CanonicalBase` declarative base (so they never pollute `db.metadata` used by the
Phase 1 SQLite dev fallback). They are mapped when `create_app` runs on a PostgreSQL DSN and
work directly with Flask-SQLAlchemy's `db.session`. Use these models in service/repository
layers; never put business logic in route handlers.

## Automated Database Tests

`backend/tests/test_database.py` exercises the real PostgreSQL engine: schema/timestamps/RLS
enablement, soft-delete scope, notification↔syllabus M:N, approved-version trigger, lesson-topic
requirement, bilingual sections, one-class-per-day GiST exclusion, quiz/attempt/answer chain,
transaction rollback, and role/column-level security for `student`, `teacher`, `admin`,
`service_role`, and `anon`.

When `TEST_DATABASE_URL` is unset these tests skip; the rest of the suite runs against SQLite.

```powershell
# One-command local validation (starts a temporary PostgreSQL 18 cluster, migrates,
# seeds demo data, runs pytest, then stops the cluster):
cd backend
.venv\Scripts\python scripts/validate_database.py

# Or against an existing PostgreSQL / Supabase database:
$env:TEST_DATABASE_URL = "postgresql://..."
.venv\Scripts\python -m db.run_migrations --demo-seed
.venv\Scripts\python -m pytest -q
```
