"""Integration tests for the canonical PostgreSQL/Supabase schema, constraints and RLS.

Requires TEST_DATABASE_URL pointing to a PostgreSQL database with migrations applied.
Skipped automatically when TEST_DATABASE_URL is unset (e.g. SQLite-only local dev).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg
import pytest

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not configured"
)

DSN = os.environ["TEST_DATABASE_URL"] if os.getenv("TEST_DATABASE_URL") else ""

ADMIN_ID = "9a000000-0000-4000-8000-000000000001"
TEACHER_ID = "9a000000-0000-4000-8000-000000000002"
STUDENT_ID = "9a000000-0000-4000-8000-000000000003"
OTHER_PROFILE_ID = ADMIN_ID

SYLLABUS_ID = "9a000000-0000-4000-8000-000000000010"
SUBJECT_ID = "9a000000-0000-4000-8000-000000000020"
OTHER_SUBJECT_ID = "9a000000-0000-4000-8000-000000000021"
UNIT_ID = "9a000000-0000-4000-8000-000000000030"
TOPIC_1 = "9a000000-0000-4000-8000-000000000040"
TOPIC_2 = "9a000000-0000-4000-8000-000000000041"
ASSIGNMENT_ID = "9a000000-0000-4000-8000-000000000050"
LESSON_ID = "9a000000-0000-4000-8000-000000000060"
SECTION_EN = "9a000000-0000-4000-8000-000000000070"
QUIZ_ID = "9a000000-0000-4000-8000-000000000100"
QUESTION_ID = "9a000000-0000-4000-8000-000000000110"
OPTION_CORRECT = "9a000000-0000-4000-8000-000000000120"
OPTION_WRONG = "9a000000-0000-4000-8000-000000000121"

MANAGED_TABLES = (
    "roles",
    "profiles",
    "notifications",
    "notification_syllabus_versions",
    "syllabus_versions",
    "subjects",
    "syllabus_units",
    "syllabus_topics",
    "teachers",
    "teacher_assignments",
    "lessons",
    "lesson_sections",
    "lesson_references",
    "lesson_progress",
    "lesson_schedules",
    "quizzes",
    "questions",
    "question_options",
    "question_explanations",
    "quiz_attempts",
    "student_answers",
    "mock_exams",
    "mock_exam_sections",
    "revision_tasks",
    "bookmarks",
    "current_affairs",
    "content_reviews",
    "audit_logs",
)


@pytest.fixture()
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(DSN, autocommit=True) as connection:
        yield connection


@contextmanager
def as_role(
    conn: psycopg.Connection[Any], role: str, uid: str | None = None
) -> Iterator[psycopg.Connection[Any]]:
    """Run statements under a Supabase role with the given auth.uid() claim."""
    with conn.transaction():
        conn.execute(f"SET LOCAL ROLE {role}")
        if uid is not None:
            conn.execute("SELECT set_config('request.jwt.claim.sub', %s, true)", (uid,))
        yield conn


def normalize(value: Any) -> Any:
    return str(value) if isinstance(value, UUID) else value


def scalar(conn: psycopg.Connection[Any], sql: str, params: tuple[object, ...] = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    return None if row is None else normalize(row[0])


def column(conn: psycopg.Connection[Any], sql: str, params: tuple[object, ...] = ()) -> list[Any]:
    return [normalize(row[0]) for row in conn.execute(sql, params).fetchall()]


# ============================ schema & constraints ============================


def test_all_required_tables_exist_with_uuid_pks_and_timestamps(
    conn: psycopg.Connection[Any],
) -> None:
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    }
    assert set(MANAGED_TABLES).issubset(tables)

    for table in MANAGED_TABLES:
        pk_type = (
            scalar(
                conn,
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s AND column_name = 'id'",
                (table,),
            )
            if table != "notification_syllabus_versions"
            else "uuid"
        )
        assert pk_type == "uuid", f"{table}: primary key must be UUID"

        for ts in ("created_at", "updated_at"):
            col_type = scalar(
                conn,
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s AND column_name = %s",
                (table, ts),
            )
            assert col_type == "timestamp with time zone", f"{table}.{ts} missing or wrong type"

        rls = scalar(conn, "SELECT relrowsecurity FROM pg_class WHERE relname = %s", (table,))
        assert rls is True, f"RLS not enabled on {table}"


def test_soft_delete_only_on_appropriate_entities(conn: psycopg.Connection[Any]) -> None:
    soft_deletable = {
        "profiles",
        "subjects",
        "syllabus_units",
        "syllabus_topics",
        "lessons",
        "questions",
        "quizzes",
        "mock_exams",
        "current_affairs",
    }
    for table in MANAGED_TABLES:
        has_deleted_at = bool(
            scalar(
                conn,
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s AND column_name = 'deleted_at'",
                (table,),
            )
        )
        assert has_deleted_at == (table in soft_deletable), f"Unexpected soft delete on {table}"


def test_notification_has_multiple_syllabus_versions(conn: psycopg.Connection[Any]) -> None:
    notification_id = "9a000000-0000-4000-8000-000000000140"
    second_syllabus = "9a000000-0000-4000-8000-000000000011"
    with conn.transaction():
        conn.execute(
            "INSERT INTO public.syllabus_versions (id, code, title, status) "
            "VALUES (%s, 'DEMO-SECOND', 'Second Version', 'draft')",
            (second_syllabus,),
        )
        conn.execute(
            "INSERT INTO public.notification_syllabus_versions "
            "(notification_id, syllabus_version_id) VALUES (%s, %s)",
            (notification_id, second_syllabus),
        )
        count = scalar(
            conn,
            "SELECT count(*) FROM public.notification_syllabus_versions WHERE notification_id = %s",
            (notification_id,),
        )
        assert count == 2


def test_syllabus_hierarchy_and_approved_version_guard(conn: psycopg.Connection[Any]) -> None:
    assert (
        scalar(conn, "SELECT status FROM public.syllabus_versions WHERE id = %s", (SYLLABUS_ID,))
        == "approved"
    )
    assert (
        scalar(conn, "SELECT syllabus_version_id FROM public.subjects WHERE id = %s", (SUBJECT_ID,))
        == SYLLABUS_ID
    )
    assert (
        scalar(conn, "SELECT subject_id FROM public.syllabus_units WHERE id = %s", (UNIT_ID,))
        == SUBJECT_ID
    )
    assert (
        scalar(
            conn,
            "SELECT count(*) FROM public.syllabus_topics WHERE syllabus_version_id = %s",
            (SYLLABUS_ID,),
        )
        == 2
    )

    # A topic attached to a non-approved syllabus version is rejected by trigger.
    with conn.transaction():
        conn.execute(
            "INSERT INTO public.syllabus_versions (id, code, title, status) "
            "VALUES ('9a000000-0000-4000-8000-000000000012', 'DRAFT-G2', 'Draft', 'draft')"
        )
        conn.execute(
            "INSERT INTO public.subjects (id, syllabus_version_id, code, name) "
            "VALUES ('9a000000-0000-4000-8000-000000000022', "
            "'9a000000-0000-4000-8000-000000000012', 'NEW', 'New Subject')"
        )
        conn.execute(
            "INSERT INTO public.syllabus_units "
            "(id, subject_id, syllabus_version_id, unit_number, code, title) "
            "VALUES ('9a000000-0000-4000-8000-000000000031', "
            "'9a000000-0000-4000-8000-000000000022', "
            "'9a000000-0000-4000-8000-000000000012', 1, 'U1', 'Unit 1')"
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO public.syllabus_topics "
                "(unit_id, subject_id, syllabus_version_id, topic_number, code, title) "
                "VALUES ('9a000000-0000-4000-8000-000000000031', "
                "'9a000000-0000-4000-8000-000000000022', '9a000000-0000-4000-8000-000000000012', "
                "1, 'T1', 'Topic 1')"
            )


def test_lesson_topic_mapping_and_bilingual_sections(conn: psycopg.Connection[Any]) -> None:
    assert (
        scalar(conn, "SELECT syllabus_topic_id FROM public.lessons WHERE id = %s", (LESSON_ID,))
        == TOPIC_1
    )
    langs = {
        row[0]
        for row in conn.execute(
            "SELECT language_code FROM public.lesson_sections WHERE lesson_id = %s", (LESSON_ID,)
        ).fetchall()
    }
    assert langs == {"en", "te"}

    with pytest.raises(psycopg.errors.NotNullViolation), conn.transaction():
        conn.execute(
            "INSERT INTO public.lessons "
            "(syllabus_topic_id, subject_id, syllabus_version_id, title) "
            "VALUES (NULL, %s, %s, 'Orphan lesson')",
            (SUBJECT_ID, SYLLABUS_ID),
        )


def test_one_class_per_day_per_learning_path_and_multi_cohort(
    conn: psycopg.Connection[Any],
) -> None:
    sql = (
        "INSERT INTO public.lesson_schedules "
        "(lesson_id, cohort, learning_path, scheduled_date, status) "
        "VALUES (%s, %s, %s, %s, 'scheduled')"
    )
    # Different cohort on same path/day is allowed.
    with conn.transaction():
        conn.execute(sql, (LESSON_ID, "2026-cohort-b", "gs-paper-1", "2026-12-28"))
    # A second class (even a different lesson) on the same cohort + path + day
    # is blocked by the GiST EXCLUDE constraint (one class per day per learning path).
    with pytest.raises(psycopg.errors.ExclusionViolation), conn.transaction():
        conn.execute(
            "INSERT INTO public.lesson_schedules "
            "(lesson_id, cohort, learning_path, scheduled_date, status) "
            "VALUES (%s, '2026-cohort-a', 'gs-paper-1', '2026-12-28', 'scheduled')",
            ("9a000000-0000-4000-8000-000000000061",),
        )
    # Same cohort + day on a DIFFERENT learning path is allowed.
    with conn.transaction():
        conn.execute(sql, (LESSON_ID, "2026-cohort-a", "gs-paper-2", "2026-12-28"))


def test_quiz_attempt_and_student_answer_chain(conn: psycopg.Connection[Any]) -> None:
    attempt_id = "9a000000-0000-4000-8000-000000000200"
    with conn.transaction():
        conn.execute(
            "INSERT INTO public.quiz_attempts (id, quiz_id, profile_id, attempt_number) "
            "VALUES (%s, %s, %s, 1)",
            (attempt_id, QUIZ_ID, STUDENT_ID),
        )
        conn.execute(
            "INSERT INTO public.student_answers "
            "(quiz_attempt_id, question_id, selected_option_ids) VALUES (%s, %s, %s)",
            (attempt_id, QUESTION_ID, [OPTION_CORRECT]),
        )
        assert (
            scalar(
                conn,
                "SELECT count(*) FROM public.student_answers WHERE quiz_attempt_id = %s",
                (attempt_id,),
            )
            == 1
        )


def test_transaction_rollback_on_constraint_violation(conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
        conn.execute(
            "INSERT INTO public.roles (code, name) VALUES ('student', 'Duplicate Student')"
        )
    assert scalar(conn, "SELECT count(*) FROM public.roles WHERE code = 'student'") == 1


# ============================ RLS & column security ============================


def test_student_profile_isolation(conn: psycopg.Connection[Any]) -> None:
    with as_role(conn, "authenticated", STUDENT_ID) as c:
        visible = column(c, "SELECT id FROM public.profiles")
        assert visible == [STUDENT_ID]
        assert (
            c.execute("SELECT id FROM public.profiles WHERE id = %s", (ADMIN_ID,)).fetchall() == []
        )


def test_student_reads_published_lessons_and_questions_without_answers(
    conn: psycopg.Connection[Any],
) -> None:
    with as_role(conn, "authenticated", STUDENT_ID) as c:
        assert scalar(c, "SELECT count(*) FROM public.lessons") == 1
        assert scalar(c, "SELECT count(*) FROM public.questions") == 1
        # Correct answer and answer key columns must be inaccessible.
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("SELECT is_correct FROM public.question_options")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("SELECT answer_key FROM public.question_explanations")
        assert "is_correct" not in [
            d.name
            for d in c.execute("SELECT * FROM public.student_question_options LIMIT 0").description
        ]
        assert "answer_key" not in [
            d.name
            for d in c.execute(
                "SELECT * FROM public.student_question_explanations LIMIT 0"
            ).description
        ]
        # Safe student-facing views expose question content without key columns.
        options = c.execute("SELECT * FROM public.student_question_options").fetchall()
        assert len(options) == 4
        explanations = c.execute("SELECT * FROM public.student_question_explanations").fetchall()
        assert len(explanations) == 1


def test_student_cannot_modify_grades_or_correct_answers(conn: psycopg.Connection[Any]) -> None:
    with as_role(conn, "authenticated", STUDENT_ID) as c:
        # RLS authoring policies match 0 rows for a student: no answer key change occurs.
        cursor = c.execute(
            "UPDATE public.question_options SET is_correct = true WHERE id = %s", (OPTION_WRONG,)
        )
        assert cursor.rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute(
                "UPDATE public.quiz_attempts SET score = 100 WHERE id = "
                "'9a000000-0000-4000-8000-000000000201'"
            )
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("INSERT INTO public.audit_logs (action) VALUES ('tamper')")

    assert (
        scalar(
            conn, "SELECT is_correct FROM public.question_options WHERE id = %s", (OPTION_WRONG,)
        )
        is False
    )


def test_student_can_access_own_progress_and_attempts_only(conn: psycopg.Connection[Any]) -> None:
    attempt_id = "9a000000-0000-4000-8000-000000000202"
    with conn.transaction():
        conn.execute(
            "INSERT INTO public.quiz_attempts (id, quiz_id, profile_id, attempt_number) "
            "VALUES (%s, %s, %s, 2)",
            (attempt_id, QUIZ_ID, OTHER_PROFILE_ID),
        )
        conn.execute(
            "INSERT INTO public.lesson_progress (profile_id, lesson_id, status, percent_complete) "
            "VALUES (%s, %s, 'in_progress', 40)",
            (STUDENT_ID, LESSON_ID),
        )
    with as_role(conn, "authenticated", STUDENT_ID) as c:
        assert scalar(c, "SELECT count(*) FROM public.lesson_progress") == 1
        assert column(c, "SELECT profile_id FROM public.quiz_attempts") == [STUDENT_ID]


def test_teacher_assigned_subject_access_and_draft_authoring(conn: psycopg.Connection[Any]) -> None:
    draft_lesson = "9a000000-0000-4000-8000-000000000300"
    draft_quiz = "9a000000-0000-4000-8000-000000000301"
    unassigned_lesson = "9a000000-0000-4000-8000-000000000302"
    with as_role(conn, "authenticated", TEACHER_ID) as c:
        assigned = column(c, "SELECT subject_id FROM public.teacher_assignments")
        assert assigned == [SUBJECT_ID]
        assert SUBJECT_ID in column(c, "SELECT id FROM public.subjects")
        # Draft creation within assigned subject succeeds.
        c.execute(
            "INSERT INTO public.lessons "
            "(id, syllabus_topic_id, subject_id, syllabus_version_id, teacher_id, title, status) "
            "VALUES (%s, %s, %s, %s, %s, 'Teacher Draft', 'draft')",
            (draft_lesson, TOPIC_1, SUBJECT_ID, SYLLABUS_ID, TEACHER_ID),
        )
        c.execute(
            "INSERT INTO public.quizzes "
            "(id, subject_id, teacher_id, title, status) "
            "VALUES (%s, %s, %s, 'Teacher Quiz Draft', 'draft')",
            (draft_quiz, SUBJECT_ID, TEACHER_ID),
        )
        # Publishing is forbidden (no can_publish_content permission).
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute(
                "UPDATE public.lessons SET status = 'published', "
                "published_at = now() WHERE id = %s",
                (draft_lesson,),
            )
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute(
                "UPDATE public.quizzes SET status = 'published', "
                "published_at = now() WHERE id = %s",
                (draft_quiz,),
            )
        # Draft creation in an unassigned subject fails RLS WITH CHECK.
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute(
                "INSERT INTO public.lessons "
                "(id, syllabus_topic_id, subject_id, syllabus_version_id, "
                "teacher_id, title, status) "
                "VALUES (%s, %s, %s, %s, %s, 'Unauthorized Draft', 'draft')",
                (unassigned_lesson, TOPIC_1, OTHER_SUBJECT_ID, SYLLABUS_ID, TEACHER_ID),
            )


def test_admin_can_manage_syllabus_and_approvals(conn: psycopg.Connection[Any]) -> None:
    with as_role(conn, "authenticated", ADMIN_ID) as c:
        assert scalar(c, "SELECT count(*) FROM public.subjects") == 2
        assert scalar(c, "SELECT count(*) FROM public.teacher_assignments") == 1
        assert scalar(c, "SELECT count(*) FROM public.audit_logs") == 0
        c.execute(
            "INSERT INTO public.content_reviews "
            "(entity_type, entity_id, reviewer_id, decision, reviewed_at) "
            "VALUES ('lesson', %s, %s, 'approved', now())",
            (LESSON_ID, ADMIN_ID),
        )
        assert scalar(c, "SELECT decision FROM public.content_reviews") == "approved"


def test_service_role_bypasses_rls_for_grading_and_audit(conn: psycopg.Connection[Any]) -> None:
    attempt_id = "9a000000-0000-4000-8000-000000000203"
    with conn.transaction():
        conn.execute("SET LOCAL ROLE service_role")
        conn.execute(
            "INSERT INTO public.quiz_attempts (id, quiz_id, profile_id, attempt_number) "
            "VALUES (%s, %s, %s, 3)",
            (attempt_id, QUIZ_ID, STUDENT_ID),
        )
        conn.execute(
            "UPDATE public.quiz_attempts SET score = 1, max_score = 1, percentage = 100, "
            "is_passed = true, grading_locked = true WHERE id = %s",
            (attempt_id,),
        )
        conn.execute(
            "INSERT INTO public.audit_logs (actor_id, action, entity_type, entity_id) "
            "VALUES (%s, 'quiz.graded', 'quiz_attempt', %s)",
            (ADMIN_ID, attempt_id),
        )
        assert scalar(conn, "SELECT count(*) FROM public.audit_logs") == 1


def test_anon_has_no_table_privileges(conn: psycopg.Connection[Any]) -> None:
    with as_role(conn, "anon") as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("SELECT * FROM public.profiles")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("SELECT * FROM public.question_options")


def test_sqlalchemy_models_register_on_postgresql_app() -> None:
    from app import create_app
    from app.config.settings import Settings
    from app.db_models import CANONICAL_MODELS, CanonicalBase, Profile
    from app.extensions.database import db

    settings = Settings(
        flask_env="testing",
        secret_key="test-secret-key",
        database_url=DSN,
        log_format="console",
    )
    app = create_app(settings)
    with app.app_context():
        for model in CANONICAL_MODELS:
            assert model.__tablename__ in CanonicalBase.metadata.tables
        profiles = db.session.execute(db.select(Profile)).scalars().all()
        assert len(profiles) >= 3
        assert all(p.id and p.role_id and p.email for p in profiles)
        db.session.remove()


def test_auth_service_loads_role_from_trusted_profiles() -> None:
    """Role/permissions come from canonical profiles/roles, never token claims."""
    from app import create_app
    from app.config.settings import Settings
    from app.extensions.database import db

    settings = Settings(
        flask_env="testing",
        secret_key="test-secret-key",
        database_url=DSN,
        log_format="console",
    )
    app = create_app(settings)
    user_service = app.extensions["user_service"]
    with app.app_context():
        for uid, email, expected_role in (
            (ADMIN_ID, "admin@example.com", "admin"),
            (TEACHER_ID, "teacher@example.com", "teacher"),
            (STUDENT_ID, "student@example.com", "student"),
        ):
            # Deliberately claim admin in the token to prove it is ignored.
            claims = {
                "sub": uid,
                "email": email,
                "app_metadata": {"role": "admin"},
            }
            identity = user_service.get_or_create_from_claims(claims)
            assert identity.role == expected_role
            assert identity.identity_id == uid
        db.session.remove()


def test_application_auth_tables_are_private_and_profiles_are_provider_neutral(
    conn: psycopg.Connection[Any],
) -> None:
    for table in ("auth_accounts", "auth_action_tokens", "auth_sessions"):
        assert scalar(
            conn,
            "SELECT relrowsecurity FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname = %s",
            (table,),
        ) is True
        assert scalar(
            conn,
            "SELECT has_table_privilege('authenticated', %s, 'SELECT')",
            (f"public.{table}",),
        ) is False

    assert scalar(
        conn,
        "SELECT count(*) FROM pg_constraint "
        "WHERE conrelid = 'public.profiles'::regclass "
        "AND confrelid = to_regclass('auth.users')",
    ) == 0
