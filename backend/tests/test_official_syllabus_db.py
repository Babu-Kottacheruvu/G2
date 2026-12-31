"""PostgreSQL validation tests for migration 009 and canonical syllabus mirroring."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from uuid import uuid4

import jwt
import psycopg
import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.auth.models import AuthSession
from app.modules.official_syllabus.service import NotificationExtractionService
from app.modules.official_syllabus.storage import LocalPrivateStorage
from tests.test_official_syllabus import FaithfulClassifier, build_pdf

DSN = os.getenv("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not configured")

ADMIN_UID = "9a000000-0000-4000-8000-000000000001"
STUDENT_UID = "9a000000-0000-4000-8000-000000000003"

EXTRACTION_TABLES = (
    "official_notifications",
    "official_notification_pages",
    "extraction_runs",
    "syllabus_nodes",
    "extraction_warnings",
    "official_syllabus_versions",
    "published_syllabus_nodes",
    "syllabus_stages",
    "syllabus_papers",
    "syllabus_subtopics",
)


@pytest.fixture()
def conn() -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(DSN, autocommit=True) as connection:
        yield connection


@contextmanager
def as_role(
    conn: psycopg.Connection[Any], role: str, uid: str | None = None
) -> Iterator[psycopg.Connection[Any]]:
    with conn.transaction():
        conn.execute(f"SET LOCAL ROLE {role}")
        if uid is not None:
            conn.execute("SELECT set_config('request.jwt.claim.sub', %s, true)", (uid,))
        yield conn


@pytest.fixture()
def pg_app() -> Iterator[Flask]:
    settings = Settings(
        flask_env="testing",
        secret_key="test-secret-key",
        database_url=DSN,
        log_format="console",
    )
    application = create_app(settings)
    application.extensions["notification_extraction_service"] = NotificationExtractionService(
        settings,
        storage=LocalPrivateStorage(settings),
        classifier_factory=lambda _: FaithfulClassifier(),
    )
    with application.app_context():
        yield application
        db.session.remove()


def _headers(app: Flask, uid: str, email: str) -> dict[str, str]:
    now = datetime.now(UTC)
    session_id = str(uuid4())
    token = jwt.encode(
        {
            "sub": uid,
            "jti": session_id,
            "email": email,
            "aud": "group2-web",
            "iss": "group2-academy",
            "iat": now,
            "exp": now + timedelta(minutes=15),
        },
        app.config["SETTINGS"].secret_key,
        algorithm="HS256",
    )
    with app.app_context():
        db.session.add(
            AuthSession(
                session_id=session_id,
                identity_id=uid,
                expires_at=now + timedelta(minutes=15),
                created_at=now,
            )
        )
        db.session.commit()
    return {"Authorization": f"Bearer {token}"}


def test_extraction_tables_have_uuid_pks_and_rls(conn: psycopg.Connection[Any]) -> None:
    for table in EXTRACTION_TABLES:
        assert (
            conn.execute(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s AND column_name = 'id'",
                (table,),
            ).fetchone()[0]
            == "uuid"
        )
        assert (
            conn.execute(
                "SELECT relrowsecurity FROM pg_class WHERE relname = %s AND relnamespace = "
                "'public'::regnamespace",
                (table,),
            ).fetchone()[0]
            is True
        )
        tables = conn.execute(
            "SELECT grantee, privilege_type FROM information_schema.role_table_grants "
            "WHERE table_schema = 'public' AND table_name = %s",
            (table,),
        ).fetchall()
        service_privileges = {str(r[1]) for r in tables if r[0] == "service_role"}
        assert {"SELECT", "INSERT", "UPDATE", "DELETE"} <= service_privileges
        assert not any(r[0] == "anon" for r in tables)

    columns = {
        row[0]
        for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'syllabus_topics'"
        ).fetchall()
    }
    assert {"source_pages", "official_wording", "is_ambiguous", "ambiguity_note"} <= columns
    page_columns = {
        row[0]
        for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'official_notification_pages'"
        ).fetchall()
    }
    assert "manual_transcription" in page_columns


def test_rls_allows_admin_drafts_and_hides_them_from_students(
    conn: psycopg.Connection[Any],
) -> None:
    # Seed a private draft notification as the privileged service role.
    with as_role(conn, "service_role"):
        conn.execute(
            "INSERT INTO public.official_notifications "
            "(title, original_filename, storage_bucket, storage_path, file_size_bytes, "
            " file_sha256, uploaded_by) "
            "VALUES ('RLS probe', 'probe.pdf', 'test', 'probe.pdf', 100, repeat('a', 64), %s)",
            (ADMIN_UID,),
        )
    with as_role(conn, "authenticated", ADMIN_UID):
        assert conn.execute("SELECT public.can_manage_syllabus()").fetchone()[0] is True
        assert conn.execute("SELECT count(*) FROM public.official_notifications").fetchone()[0] >= 1
    with as_role(conn, "authenticated", STUDENT_UID):
        assert conn.execute("SELECT public.can_manage_syllabus()").fetchone()[0] is False
        assert conn.execute("SELECT count(*) FROM public.official_notifications").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM public.syllabus_nodes").fetchone()[0] == 0


def test_approved_notification_mirrors_into_canonical_tables_with_stable_ids(
    pg_app: Flask,
) -> None:
    client: FlaskClient = pg_app.test_client()
    admin_headers = _headers(pg_app, ADMIN_UID, "admin@example.com")
    me = client.get("/api/v1/auth/me", headers=admin_headers)
    assert me.get_json()["data"]["role"] == "admin"

    uploaded = client.post(
        "/api/v1/admin/notifications/upload",
        headers=admin_headers,
        data={"file": (BytesIO(build_pdf()), "appsc_notification.pdf")},
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 201, uploaded.get_json()
    notification_id = uploaded.get_json()["data"]["id"]

    extracted = client.post(
        f"/api/v1/admin/notifications/{notification_id}/extract", headers=admin_headers
    )
    assert extracted.status_code == 200, extracted.get_json()
    preview = extracted.get_json()["data"]
    assert preview["extraction_runs"][0]["progress_percent"] == 100
    assert preview["extraction_runs"][0]["status"] == "completed"
    assert len(preview["nodes"]) >= 10

    unresolved = [w for w in preview["warnings"] if not w["is_resolved"]]
    if unresolved:
        saved = client.put(
            f"/api/v1/admin/notifications/{notification_id}/syllabus",
            headers=admin_headers,
            json={
                "nodes": preview["nodes"],
                "acknowledge_warning_ids": [w["id"] for w in unresolved],
            },
        )
        assert saved.status_code == 200, saved.get_json()
        preview = saved.get_json()["data"]

    approved = client.post(
        f"/api/v1/admin/notifications/{notification_id}/approve",
        headers=admin_headers,
        json={"verified": True},
    )
    assert approved.status_code == 200, approved.get_json()
    version_id = approved.get_json()["data"]["version"]["id"]

    # Every canonical mirrored topic/subtopic keeps the exact stable draft UUID.
    with psycopg.connect(DSN, autocommit=True) as conn:
        topic_ids = {
            str(row[0])
            for row in conn.execute(
                "SELECT id FROM public.syllabus_topics WHERE syllabus_version_id = %s",
                (version_id,),
            ).fetchall()
        }
        subtopic_ids = {
            str(row[0])
            for row in conn.execute(
                "SELECT id FROM public.syllabus_subtopics WHERE syllabus_version_id = %s",
                (version_id,),
            ).fetchall()
        }
        draft_topics = {
            str(n["id"]) for n in preview["nodes"] if n["node_type"] in ("topic", "subtopic")
        }
        assert topic_ids | subtopic_ids == draft_topics
        assert (
            conn.execute(
                "SELECT count(*) FROM public.syllabus_versions WHERE is_current = true"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT is_current FROM public.syllabus_versions WHERE id = %s", (version_id,)
            ).fetchone()[0]
            is True
        )
