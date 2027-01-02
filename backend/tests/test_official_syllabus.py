"""Official APPSC notification extraction, accuracy validation and approval tests."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from uuid import uuid4

import jwt
import pymupdf as fitz
import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.config.settings import Settings
from app.extensions.database import db
from app.modules.auth.models import AuthSession
from app.modules.official_syllabus.classifier import (
    ClassificationError,
    GroqSyllabusClassifier,
    render_page_prompt,
)
from app.modules.official_syllabus.models import OfficialSyllabusVersion, SyllabusNode
from app.modules.official_syllabus.pdf_processor import (
    extract_pages,
    normalize_for_match,
    validate_pdf_upload,
)
from app.modules.official_syllabus.schemas import ExtractedSyllabus
from app.modules.official_syllabus.service import NotificationExtractionService
from app.modules.official_syllabus.storage import LocalPrivateStorage
from app.modules.official_syllabus.validator import validate_clauses_and_coverage
from app.modules.users.models import User

PAGE_1 = """APPSC GROUP 2 NOTIFICATION
Notification No: 02/2026
Date: 15-06-2026
Examination: APPSC Group 2 Services Preliminary Examination 2026
Preliminary Examination: Paper I - General Studies and General Abilities
Marks: 150
Duration: 150 Minutes
Negative marking: One third (1/3) of a mark will be deducted for each wrong answer.
Unit 1: General Knowledge and Current Affairs
Topic 1: Indian Polity and Governance
Subtopic 1: Constitution of India and Fundamental Rights
Subtopic 2: Parliament and State Legislatures
Unit 2: History and Geography
Topic 1: History of Andhra Pradesh
Subtopic 1: Medieval History of Andhra Pradesh
"""

PAGE_2 = """Main Examination: Paper II - General Studies (Arts)
Marks: 250
Duration: 180 Minutes
Negative marking: No negative marking.
Unit 1: Indian Economy
Topic 1: Planning and Economic Reforms
Subtopic 1: Five Year Plans and NITI Aayog
"""


def build_pdf(pages: list[str] | None = None) -> bytes:
    doc = fitz.open()  # type: ignore[no-untyped-call]
    for text in pages if pages is not None else [PAGE_1, PAGE_2]:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=9, lineheight=1.35)
    data = doc.tobytes()  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return bytes(data)


def token_for(app: Flask, sub: str, email: str) -> str:
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=15)
    session_id = str(uuid4())
    token = str(
        jwt.encode(
            {
                "sub": sub,
                "jti": session_id,
                "email": email,
                "aud": "group2-web",
                "iss": "group2-academy",
                "iat": now,
                "exp": expires_at,
            },
            app.config["SETTINGS"].secret_key,
            algorithm="HS256",
        )
    )
    with app.app_context():
        db.session.add(
            AuthSession(
                session_id=session_id,
                identity_id=sub,
                expires_at=expires_at,
                created_at=now,
            )
        )
        db.session.commit()
    return token


def headers_for(app: Flask, sub: str, email: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token_for(app, sub, email)}"}


@pytest.fixture()
def admin_headers(app: Flask) -> dict[str, str]:
    headers = headers_for(app, "official-admin", "admin@example.com")
    assert client_me_ok(app, headers)
    user = db.session.query(User).filter_by(identity_id="official-admin").one()
    user.role = "admin"
    db.session.commit()
    return headers


def client_me_ok(app: Flask, headers: dict[str, str]) -> bool:
    return app.test_client().get("/api/v1/auth/me", headers=headers).status_code == 200


@pytest.fixture()
def extraction_service(app: Flask) -> NotificationExtractionService:
    """Inject a faithful classifier double so tests stay deterministic without Groq calls."""
    service = NotificationExtractionService(
        app.config["SETTINGS"],
        storage=LocalPrivateStorage(app.config["SETTINGS"]),
        classifier_factory=lambda _settings: FaithfulClassifier(),
    )
    app.extensions["notification_extraction_service"] = service
    return service


def upload_pdf(
    client: FlaskClient,
    headers: dict[str, str],
    *,
    filename: str = "appsc_group2_notification.pdf",
    data: bytes | None = None,
    revision_of_id: str | None = None,
) -> Any:
    form: dict[str, Any] = {"file": (BytesIO(data if data is not None else build_pdf()), filename)}
    if revision_of_id:
        form["revision_of_id"] = revision_of_id
    return client.post(
        "/api/v1/admin/notifications/upload",
        headers=headers,
        data=form,
        content_type="multipart/form-data",
    )


class FaithfulClassifier:
    """Schema-valid test double transcribing verbatim clauses from the fixture PDF."""

    model_name = "test-faithful-classifier"

    def __init__(self, *, invent_topic: bool = False) -> None:
        self.invent_topic = invent_topic

    def classify(self, pages: list[dict[str, Any]]) -> ExtractedSyllabus:
        text_by_page: dict[int, str] = {int(p["page_number"]): str(p["raw_text"]) for p in pages}

        def clause(page: int, needle: str) -> str:
            for line in text_by_page[page].splitlines():
                if needle in line:
                    return line.strip()
            raise AssertionError(f"Missing expected fixture line: {needle}")

        topics = [
            {
                "code": "T1",
                "title": "Indian Polity and Governance",
                "official_wording": clause(1, "Topic 1: Indian Polity"),
                "source_pages": [1],
                "source_excerpt": clause(1, "Topic 1: Indian Polity"),
                "display_order": 1,
                "is_ambiguous": False,
                "ambiguity_note": None,
                "subtopics": [
                    {
                        "code": "ST1",
                        "title": "Constitution of India and Fundamental Rights",
                        "official_wording": clause(1, "Subtopic 1: Constitution"),
                        "source_pages": [1],
                        "source_excerpt": clause(1, "Subtopic 1: Constitution"),
                        "display_order": 1,
                        "is_ambiguous": False,
                        "ambiguity_note": None,
                    },
                    {
                        "code": "ST2",
                        "title": "Parliament and State Legislatures",
                        "official_wording": clause(1, "Subtopic 2: Parliament"),
                        "source_pages": [1],
                        "source_excerpt": clause(1, "Subtopic 2: Parliament"),
                        "display_order": 2,
                        "is_ambiguous": False,
                        "ambiguity_note": None,
                    },
                ],
            },
            {
                "code": "T1",
                "title": "History of Andhra Pradesh",
                "official_wording": clause(1, "Topic 1: History"),
                "source_pages": [1],
                "source_excerpt": clause(1, "Topic 1: History"),
                "display_order": 1,
                "is_ambiguous": False,
                "ambiguity_note": None,
                "subtopics": [
                    {
                        "code": "ST1",
                        "title": "Medieval History of Andhra Pradesh",
                        "official_wording": clause(1, "Subtopic 1: Medieval"),
                        "source_pages": [1],
                        "source_excerpt": clause(1, "Subtopic 1: Medieval"),
                        "display_order": 1,
                        "is_ambiguous": False,
                        "ambiguity_note": None,
                    }
                ],
            },
        ]
        if self.invent_topic:
            topics.append(
                {
                    "code": "T99",
                    "title": "Invented Quantum Administration Topic",
                    "official_wording": "Topic 99: Invented Quantum Administration Topic",
                    "source_pages": [1],
                    "source_excerpt": clause(1, "Notification No"),
                    "display_order": 99,
                    "is_ambiguous": False,
                    "ambiguity_note": None,
                    "subtopics": [],
                }
            )
        return ExtractedSyllabus.model_validate(
            {
                "notification_number": "02/2026",
                "notification_date": "2026-06-15",
                "examination_name": "APPSC Group 2 Services Preliminary Examination 2026",
                "issuing_authority": "APPSC",
                "exam_year": 2026,
                "metadata_source_pages": [1],
                "stages": [
                    {
                        "code": "PRELIMS",
                        "title": "Preliminary Examination",
                        "official_wording": clause(1, "Preliminary Examination:"),
                        "source_pages": [1],
                        "source_excerpt": clause(1, "Preliminary Examination:"),
                        "display_order": 1,
                        "is_ambiguous": False,
                        "ambiguity_note": None,
                        "papers": [
                            {
                                "code": "PAPER-I",
                                "title": "Paper I - General Studies and General Abilities",
                                "official_wording": clause(1, "Preliminary Examination:"),
                                "source_pages": [1],
                                "source_excerpt": clause(1, "Preliminary Examination:"),
                                "display_order": 1,
                                "marks": 150,
                                "duration_minutes": 150,
                                "negative_marking": clause(1, "Negative marking:"),
                                "is_ambiguous": False,
                                "ambiguity_note": None,
                                "subjects": [
                                    {
                                        "code": "GS",
                                        "title": "General Studies",
                                        "official_wording": clause(1, "Unit 1:"),
                                        "source_pages": [1],
                                        "source_excerpt": clause(1, "Unit 1:"),
                                        "display_order": 1,
                                        "is_ambiguous": False,
                                        "ambiguity_note": None,
                                        "units": [
                                            {
                                                "code": "U1",
                                                "title": "General Knowledge and Current Affairs",
                                                "official_wording": clause(1, "Unit 1:"),
                                                "source_pages": [1],
                                                "source_excerpt": clause(1, "Unit 1:"),
                                                "display_order": 1,
                                                "is_ambiguous": False,
                                                "ambiguity_note": None,
                                                "topics": topics[:1],
                                            },
                                            {
                                                "code": "U2",
                                                "title": "History and Geography",
                                                "official_wording": clause(1, "Unit 2:"),
                                                "source_pages": [1],
                                                "source_excerpt": clause(1, "Unit 2:"),
                                                "display_order": 2,
                                                "is_ambiguous": False,
                                                "ambiguity_note": None,
                                                "topics": topics[1:],
                                            },
                                        ],
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "code": "MAINS",
                        "title": "Main Examination",
                        "official_wording": clause(2, "Main Examination:"),
                        "source_pages": [2],
                        "source_excerpt": clause(2, "Main Examination:"),
                        "display_order": 2,
                        "is_ambiguous": False,
                        "ambiguity_note": None,
                        "papers": [
                            {
                                "code": "PAPER-II",
                                "title": "Paper II - General Studies (Arts)",
                                "official_wording": clause(2, "Main Examination:"),
                                "source_pages": [2],
                                "source_excerpt": clause(2, "Main Examination:"),
                                "display_order": 1,
                                "marks": 250,
                                "duration_minutes": 180,
                                "negative_marking": clause(2, "Negative marking:"),
                                "is_ambiguous": False,
                                "ambiguity_note": None,
                                "subjects": [
                                    {
                                        "code": "ECON",
                                        "title": "Indian Economy",
                                        "official_wording": clause(2, "Unit 1:"),
                                        "source_pages": [2],
                                        "source_excerpt": clause(2, "Unit 1:"),
                                        "display_order": 1,
                                        "is_ambiguous": False,
                                        "ambiguity_note": None,
                                        "units": [
                                            {
                                                "code": "U1",
                                                "title": "Indian Economy",
                                                "official_wording": clause(2, "Unit 1:"),
                                                "source_pages": [2],
                                                "source_excerpt": clause(2, "Unit 1:"),
                                                "display_order": 1,
                                                "is_ambiguous": False,
                                                "ambiguity_note": None,
                                                "topics": [
                                                    {
                                                        "code": "T1",
                                                        "title": "Planning and Economic Reforms",
                                                        "official_wording": clause(2, "Topic 1:"),
                                                        "source_pages": [2],
                                                        "source_excerpt": clause(2, "Topic 1:"),
                                                        "display_order": 1,
                                                        "is_ambiguous": False,
                                                        "ambiguity_note": None,
                                                        "subtopics": [
                                                            {
                                                                "code": "ST1",
                                                                "title": "Five Year Plans and "
                                                                "NITI Aayog",
                                                                "official_wording": clause(
                                                                    2, "Subtopic 1:"
                                                                ),
                                                                "source_pages": [2],
                                                                "source_excerpt": clause(
                                                                    2, "Subtopic 1:"
                                                                ),
                                                                "display_order": 1,
                                                                "is_ambiguous": False,
                                                                "ambiguity_note": None,
                                                            }
                                                        ],
                                                    }
                                                ],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    },
                ],
                "ambiguity_flags": [],
            }
        )


def _unresolved_warnings(preview: dict[str, Any]) -> list[dict[str, Any]]:
    return [w for w in preview["warnings"] if not w["is_resolved"]]


def _critical_warnings(preview: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        w
        for w in _unresolved_warnings(preview)
        if w["code"] in {"clause_not_verified", "page_unreadable", "missing_metadata"}
    ]


def _extract_and_review(
    client: FlaskClient,
    headers: dict[str, str],
    notification_id: str,
    *,
    acknowledge_all: bool = True,
) -> dict[str, Any]:
    extracted = client.post(
        f"/api/v1/admin/notifications/{notification_id}/extract", headers=headers
    )
    assert extracted.status_code == 200, extracted.get_json()
    preview: dict[str, Any] = dict(extracted.get_json()["data"])
    assert preview["notification"]["status"] == "needs_review"
    assert preview["extraction_runs"][0]["progress_percent"] == 100
    if acknowledge_all:
        warnings = _unresolved_warnings(preview)
        if warnings:
            saved = client.put(
                f"/api/v1/admin/notifications/{notification_id}/syllabus",
                headers=headers,
                json={
                    "nodes": preview["nodes"],
                    "acknowledge_warning_ids": [w["id"] for w in warnings],
                },
            )
            assert saved.status_code == 200, saved.get_json()
            preview = dict(saved.get_json()["data"])
    return preview


# ============================ upload & authorization ============================


def test_upload_requires_admin_and_can_manage_syllabus(
    app: Flask, client: FlaskClient, extraction_service: NotificationExtractionService
) -> None:
    student = headers_for(app, "student-1", "student@example.com")
    assert client.get("/api/v1/auth/me", headers=student).status_code == 200

    teacher = headers_for(app, "teacher-1", "teacher@example.com")
    assert client.get("/api/v1/auth/me", headers=teacher).status_code == 200
    teacher_user = db.session.query(User).filter_by(identity_id="teacher-1").one()
    teacher_user.role = "teacher"
    db.session.commit()

    assert upload_pdf(client, student).status_code == 403
    assert upload_pdf(client, teacher).status_code == 403
    unauthenticated = client.post(
        "/api/v1/admin/notifications/upload", data={}, content_type="multipart/form-data"
    )
    assert unauthenticated.status_code == 401

    admin = headers_for(app, "admin-upload", "admin@example.com")
    assert client.get("/api/v1/auth/me", headers=admin).status_code == 200
    admin_user = db.session.query(User).filter_by(identity_id="admin-upload").one()
    admin_user.role = "admin"
    db.session.commit()
    data = build_pdf()
    created = upload_pdf(client, admin, data=data)
    assert created.status_code == 201, created.get_json()
    assert created.get_json()["data"]["file_sha256"] == hashlib.sha256(data).hexdigest()


def test_upload_rejects_invalid_pdf_format_size_and_corruption(
    client: FlaskClient, admin_headers: dict[str, str], app: Flask
) -> None:
    assert upload_pdf(client, admin_headers, filename="notification.docx").status_code == 422
    assert upload_pdf(client, admin_headers, data=b"not-a-pdf").status_code == 422
    assert upload_pdf(client, admin_headers, data=b"%PDF-1.4 broken").status_code == 422
    oversized = b"%PDF-1.4" + b"x" * (app.config["SETTINGS"].max_upload_bytes + 1)
    assert upload_pdf(client, admin_headers, data=oversized).status_code in (413, 422)
    empty = client.post(
        "/api/v1/admin/notifications/upload",
        headers=admin_headers,
        data={},
        content_type="multipart/form-data",
    )
    assert empty.status_code == 400
    assert empty.get_json()["error"]["code"] == "missing_file"

    settings: Settings = app.config["SETTINGS"]
    validate_pdf_upload("ok.pdf", build_pdf(["Short page"]), settings)


def test_original_document_is_private_and_integrity_checked(
    client: FlaskClient, admin_headers: dict[str, str], app: Flask
) -> None:
    student_headers = headers_for(app, "student-doc", "student@example.com")
    assert client.get("/api/v1/auth/me", headers=student_headers).status_code == 200
    data = build_pdf()
    notification_id = upload_pdf(client, admin_headers, data=data).get_json()["data"]["id"]
    response = client.get(
        f"/api/v1/admin/notifications/{notification_id}/document", headers=admin_headers
    )
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data == data
    assert (
        client.get(
            f"/api/v1/admin/notifications/{notification_id}/document", headers=student_headers
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/admin/notifications/{notification_id}/document").status_code == 401


# ============================ extraction & accuracy ============================


def test_extract_produces_hierarchy_with_stable_page_referenced_ids(
    client: FlaskClient,
    admin_headers: dict[str, str],
    extraction_service: NotificationExtractionService,
) -> None:
    notification_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    preview = _extract_and_review(client, admin_headers, notification_id, acknowledge_all=False)
    assert not _critical_warnings(preview), _critical_warnings(preview)
    assert preview["notification"]["notification_number"] == "02/2026"
    assert preview["notification"]["notification_date"] == "2026-06-15"
    assert preview["notification"]["page_count"] == 2
    assert len(preview["pages"]) == 2
    assert all(page["extraction_method"] == "text" for page in preview["pages"])

    hierarchy = preview["hierarchy"]
    assert [stage["node_type"] for stage in hierarchy] == ["stage", "stage"]
    prelims = hierarchy[0]
    mains = hierarchy[1]
    assert "Preliminary" in prelims["title"]
    assert "Main" in mains["title"]
    paper = prelims["children"][0]
    assert paper["marks"] == 150
    assert paper["duration_minutes"] == 150
    assert "One third" in (paper["negative_marking"] or "")
    unit = paper["children"][0]["children"][0]
    topic = unit["children"][0]
    subtopic = topic["children"][0]
    assert topic["source_pages"] == [1]
    assert "Constitution of India" in subtopic["official_wording"]
    ids = [n["id"] for n in preview["nodes"]]
    assert len(ids) == len(set(ids))
    assert all(len(n["id"]) == 36 for n in preview["nodes"])

    active = client.get("/api/v1/syllabus/active", headers=admin_headers).get_json()["data"]
    assert active["version"] is None


def test_invented_topic_is_flagged_and_blocks_approval(
    client: FlaskClient, admin_headers: dict[str, str], app: Flask
) -> None:
    app.extensions["notification_extraction_service"] = NotificationExtractionService(
        app.config["SETTINGS"],
        storage=LocalPrivateStorage(app.config["SETTINGS"]),
        classifier_factory=lambda _: FaithfulClassifier(invent_topic=True),
    )
    notification_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    preview = _extract_and_review(client, admin_headers, notification_id, acknowledge_all=False)
    invented = [w for w in _unresolved_warnings(preview) if w["code"] == "clause_not_verified"]
    assert invented
    assert "T99" in invented[0]["message"]

    blocked = client.post(
        f"/api/v1/admin/notifications/{notification_id}/approve",
        headers=admin_headers,
        json={"verified": True},
    )
    assert blocked.status_code == 409
    assert blocked.get_json()["error"]["code"] == "unresolved_warnings"

    cannot_acknowledge_critical = client.put(
        f"/api/v1/admin/notifications/{notification_id}/syllabus",
        headers=admin_headers,
        json={
            "nodes": preview["nodes"],
            "acknowledge_warning_ids": [w["id"] for w in _unresolved_warnings(preview)],
        },
    )
    assert cannot_acknowledge_critical.status_code == 422
    assert (
        cannot_acknowledge_critical.get_json()["error"]["code"]
        == "critical_warning_requires_correction"
    )

    # Human verification: remove invented clause and acknowledge non-critical coverage warnings.
    clean_nodes = [
        n
        for n in preview["nodes"]
        if "Quantum" not in n["official_wording"] and "Quantum" not in n["title"]
    ]
    saved = client.put(
        f"/api/v1/admin/notifications/{notification_id}/syllabus",
        headers=admin_headers,
        json={
            "nodes": clean_nodes,
            "notification_number": "02/2026",
            "notification_date": "2026-06-15",
            "examination_name": "APPSC Group 2 Services Preliminary Examination 2026",
            "acknowledge_warning_ids": [
                w["id"] for w in _unresolved_warnings(preview) if w["severity"] != "critical"
            ],
        },
    )
    assert saved.status_code == 200
    assert not _critical_warnings(saved.get_json()["data"])

    approved = client.post(
        f"/api/v1/admin/notifications/{notification_id}/approve",
        headers=admin_headers,
        json={"verified": True},
    )
    assert approved.status_code == 200, approved.get_json()
    version = approved.get_json()["data"]["version"]
    assert version["notification_number"] == "02/2026"
    assert version["is_current"] is True
    assert version["negative_marking_rules"]

    active = client.get("/api/v1/syllabus/active", headers=admin_headers).get_json()["data"]
    assert active["version"]["id"] == version["id"]
    assert len(active["hierarchy"]) == 2
    all_active_nodes = _flatten_tree(active["hierarchy"])
    assert {n["id"] for n in all_active_nodes} == {
        n["id"] for n in saved.get_json()["data"]["nodes"]
    }
    assert any(n["node_type"] == "subtopic" for n in all_active_nodes)


def _flatten_tree(tree: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    stack = list(tree)
    while stack:
        node = stack.pop()
        result.append(node)
        stack.extend(node["children"])
    return result


def test_approval_requires_explicit_verification_and_sets_immutable_snapshot(
    client: FlaskClient,
    admin_headers: dict[str, str],
    extraction_service: NotificationExtractionService,
) -> None:
    notification_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    preview = _extract_and_review(client, admin_headers, notification_id)
    set_exam_year = client.put(
        f"/api/v1/admin/notifications/{notification_id}/syllabus",
        headers=admin_headers,
        json={
            "nodes": preview["nodes"],
            "exam_year": 2027,
            "acknowledge_warning_ids": [],
        },
    )
    assert set_exam_year.status_code == 200

    missing_flag = client.post(
        f"/api/v1/admin/notifications/{notification_id}/approve",
        headers=admin_headers,
        json={"verified": False},
    )
    assert missing_flag.status_code == 422

    approved = client.post(
        f"/api/v1/admin/notifications/{notification_id}/approve",
        headers=admin_headers,
        json={"verified": True},
    )
    assert approved.status_code == 200
    assert approved.get_json()["data"]["version"]["exam_year"] == 2027
    assert (
        client.post(
            f"/api/v1/admin/notifications/{notification_id}/approve",
            headers=admin_headers,
            json={"verified": True},
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"/api/v1/admin/notifications/{notification_id}/syllabus",
            headers=admin_headers,
            json={"nodes": []},
        ).status_code
        == 409
    )
    assert db.session.query(OfficialSyllabusVersion).count() == 1


def test_revised_notification_creates_new_version_without_replacing_active(
    client: FlaskClient,
    admin_headers: dict[str, str],
    extraction_service: NotificationExtractionService,
) -> None:
    first_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    _extract_and_review(client, admin_headers, first_id)
    first_version = client.post(
        f"/api/v1/admin/notifications/{first_id}/approve",
        headers=admin_headers,
        json={"verified": True},
    ).get_json()["data"]["version"]

    second_data = build_pdf([PAGE_1.replace("02/2026", "03/2026"), PAGE_2])
    second = upload_pdf(client, admin_headers, data=second_data, revision_of_id=first_id)
    assert second.status_code == 201
    second_id = second.get_json()["data"]["id"]
    assert second.get_json()["data"]["revision_of_id"] == first_id

    preview = _extract_and_review(client, admin_headers, second_id)
    assert preview["notification"]["notification_number"] == "02/2026"
    corrected = client.put(
        f"/api/v1/admin/notifications/{second_id}/syllabus",
        headers=admin_headers,
        json={
            "nodes": preview["nodes"],
            "notification_number": "03/2026",
            "notification_date": "2026-06-15",
            "examination_name": "APPSC Group 2 Services Preliminary Examination 2026",
            "acknowledge_warning_ids": [w["id"] for w in _unresolved_warnings(preview)],
        },
    )
    assert corrected.status_code == 200
    approved = client.post(
        f"/api/v1/admin/notifications/{second_id}/approve",
        headers=admin_headers,
        json={"verified": True},
    )
    assert approved.status_code == 200
    second_version = approved.get_json()["data"]["version"]
    assert second_version["version_code"] != first_version["version_code"]
    assert second_version["notification_number"] == "03/2026"
    assert second_version["is_current"] is True

    old = db.session.get(OfficialSyllabusVersion, first_version["id"])
    assert old is not None and old.is_current is False and old.status == "archived"
    active = client.get("/api/v1/syllabus/active", headers=admin_headers).get_json()["data"]
    assert active["version"]["id"] == second_version["id"]

    history = client.get("/api/v1/admin/notifications", headers=admin_headers).get_json()["data"]
    assert len(history["versions"]) == 2
    assert len(history["notifications"]) == 2


def test_reject_and_reextract_flow(
    client: FlaskClient,
    admin_headers: dict[str, str],
    extraction_service: NotificationExtractionService,
) -> None:
    notification_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    _extract_and_review(client, admin_headers, notification_id)
    rejected = client.post(
        f"/api/v1/admin/notifications/{notification_id}/reject",
        headers=admin_headers,
        json={"reason": "Syllabus table was truncated in source PDF"},
    )
    assert rejected.status_code == 200
    assert rejected.get_json()["data"]["status"] == "rejected"
    assert (
        client.post(
            f"/api/v1/admin/notifications/{notification_id}/approve",
            headers=admin_headers,
            json={"verified": True},
        ).status_code
        == 409
    )
    reextract = client.post(
        f"/api/v1/admin/notifications/{notification_id}/extract", headers=admin_headers
    )
    assert reextract.status_code == 200
    assert reextract.get_json()["data"]["notification"]["status"] == "needs_review"


# ============================ edit validation ============================


def test_edit_rejects_invalid_hierarchy_and_out_of_range_pages(
    client: FlaskClient,
    admin_headers: dict[str, str],
    extraction_service: NotificationExtractionService,
) -> None:
    notification_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    preview = _extract_and_review(client, admin_headers, notification_id)
    nodes = preview["nodes"]

    orphan = [{**nodes[0], "node_type": "paper", "code": "ORPHAN", "parent_id": "missing-id"}]
    assert (
        client.put(
            f"/api/v1/admin/notifications/{notification_id}/syllabus",
            headers=admin_headers,
            json={"nodes": orphan},
        ).get_json()["error"]["code"]
        == "invalid_hierarchy"
    )
    bad_page = [
        {**node, "source_pages": [99]} if index == 0 else node for index, node in enumerate(nodes)
    ]
    response = client.put(
        f"/api/v1/admin/notifications/{notification_id}/syllabus",
        headers=admin_headers,
        json={"nodes": bad_page},
    )
    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "page_out_of_range"

    # A stage cannot be its own ancestor.
    cycle = [
        {**nodes[0], "parent_id": nodes[0]["id"]},
    ]
    assert (
        client.put(
            f"/api/v1/admin/notifications/{notification_id}/syllabus",
            headers=admin_headers,
            json={"nodes": cycle},
        ).get_json()["error"]["code"]
        == "invalid_hierarchy"
    )


def test_edit_preserves_stable_ids(
    client: FlaskClient,
    admin_headers: dict[str, str],
    extraction_service: NotificationExtractionService,
) -> None:
    notification_id = upload_pdf(client, admin_headers).get_json()["data"]["id"]
    preview = _extract_and_review(client, admin_headers, notification_id)
    nodes = preview["nodes"]
    titles = {n["id"]: n["title"] for n in nodes}
    edited = client.put(
        f"/api/v1/admin/notifications/{notification_id}/syllabus",
        headers=admin_headers,
        json={"nodes": nodes, "acknowledge_warning_ids": []},
    )
    assert edited.status_code == 200
    assert {n["id"]: n["title"] for n in edited.get_json()["data"]["nodes"]} == titles
    assert db.session.query(SyllabusNode).filter_by(notification_id=notification_id).count() == len(
        nodes
    )


def test_syllabus_titles_must_appear_on_their_cited_source_pages() -> None:
    warnings = validate_clauses_and_coverage(
        [
            {
                "id": "topic-id",
                "code": "TOPIC-1",
                "title": "Invented title",
                "official_wording": "Topic 1: Indian Polity",
                "source_excerpt": "Topic 1: Indian Polity",
                "source_pages": [1],
                "is_ambiguous": False,
            }
        ],
        [
            {
                "page_number": 1,
                "raw_text": "Topic 1: Indian Polity",
                "normalized_text": "Topic 1: Indian Polity",
                "is_readable": True,
            }
        ],
    )

    title_warnings = [warning for warning in warnings if warning["code"] == "title_not_verified"]
    assert len(title_warnings) == 1
    assert title_warnings[0]["severity"] == "critical"
    assert title_warnings[0]["node_id"] == "topic-id"


# ============================ native text / unreadable pages ============================


def test_image_only_page_requires_manual_transcription(
    client: FlaskClient, admin_headers: dict[str, str], app: Flask
) -> None:
    settings = app.config["SETTINGS"]
    short_page = extract_pages(build_pdf(["Short embedded text"]), settings)[0]
    assert short_page.extraction_method == "text"
    assert short_page.is_readable is True
    assert short_page.raw_text.strip() == "Short embedded text"

    pages = extract_pages(build_pdf([""]), settings)
    assert pages[0].extraction_method == "unreadable"
    assert pages[0].is_readable is False
    assert "manual transcription required" in pages[0].warnings[0]

    service = NotificationExtractionService(
        settings,
        storage=LocalPrivateStorage(settings),
        classifier_factory=lambda _: FaithfulClassifier(),
    )
    app.extensions["notification_extraction_service"] = service
    upload = upload_pdf(client, admin_headers, data=build_pdf([""]))
    notification_id = upload.get_json()["data"]["id"]
    failed = client.post(
        f"/api/v1/admin/notifications/{notification_id}/extract", headers=admin_headers
    )
    assert failed.status_code == 502
    preview = client.get(
        f"/api/v1/admin/notifications/{notification_id}/preview", headers=admin_headers
    ).get_json()["data"]
    assert preview["pages"][0]["extraction_method"] == "unreadable"
    assert any(w["code"] == "page_unreadable" for w in preview["warnings"])
    assert preview["extraction_runs"][0]["status"] == "failed"
    transcribed = client.put(
        f"/api/v1/admin/notifications/{notification_id}/syllabus",
        headers=admin_headers,
        json={
            "nodes": [],
            "manual_transcriptions": [{"page_number": 1, "text": PAGE_1}],
        },
    )
    assert transcribed.status_code == 200, transcribed.get_json()
    corrected_preview = transcribed.get_json()["data"]
    assert corrected_preview["pages"][0]["is_manually_transcribed"] is True
    assert corrected_preview["pages"][0]["is_readable"] is True
    assert corrected_preview["pages"][0]["text"] == PAGE_1
    assert not any(w["code"] == "page_unreadable" for w in corrected_preview["warnings"])


# ============================ classifier & storage ============================


def test_groq_classifier_validates_schema(app: Flask) -> None:
    class StubCompletions:
        def __init__(self, content: str) -> None:
            self._content = content

        def create(self, **_kwargs: Any) -> Any:
            return type(
                "Completion",
                (),
                {
                    "choices": [
                        type(
                            "Choice",
                            (),
                            {"message": type("Message", (), {"content": self._content})()},
                        )()
                    ]
                },
            )

    class StubGroq:
        def __init__(self, content: str) -> None:
            self.chat = type("Chat", (), {"completions": StubCompletions(content)})()

    settings = Settings(groq_api_key="test-key", groq_syllabus_model="test-model")
    valid = GroqSyllabusClassifier(settings, client=StubGroq('{"stages": []}'))
    assert valid.classify([{"page_number": 1, "raw_text": "APPSC"}]).stages == []
    assert "PAGE 1" in render_page_prompt([{"page_number": 1, "raw_text": "APPSC"}])

    invalid = GroqSyllabusClassifier(settings, client=StubGroq('{"unknown_field": 1}'))
    with pytest.raises(ClassificationError):
        invalid.classify([{"page_number": 1, "raw_text": "APPSC"}])

    with pytest.raises(ClassificationError):
        GroqSyllabusClassifier(Settings(groq_api_key=None), client=None)


def test_local_storage_prevents_path_traversal(app: Flask) -> None:
    storage = LocalPrivateStorage(app.config["SETTINGS"])
    bucket, path = storage.upload("notif-1", "official.pdf", build_pdf())
    assert storage.download(bucket, path).startswith(b"%PDF-")
    assert storage.signed_url(bucket, path) is None
    with pytest.raises(Exception, match="Invalid storage path"):
        storage.download("local-private", "../../secret.txt")
    assert normalize_for_match("Indian\r\n  Polity -\nGovernance") == "Indian Polity - Governance"
    assert normalize_for_match("Govern-\nment of India") == "Government of India"
