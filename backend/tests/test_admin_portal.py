from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt

from app.extensions.database import db
from app.modules.admin.models import AdminAuditLog, PortalSetting
from app.modules.admin.schemas import UserUpdateRequest
from app.modules.admin.service import AdminPortalService
from app.modules.auth.models import AuthSession
from app.modules.users.models import User


def _service(app: Any) -> AdminPortalService:
    return AdminPortalService(app.config["SETTINGS"])


def _admin_headers(app: Any, *, uid: str = "portal-admin") -> dict[str, str]:
    now = datetime.now(UTC)
    session_id = str(uuid4())
    token = jwt.encode(
        {
            "sub": uid,
            "jti": session_id,
            "email": f"{uid}@example.com",
            "aud": "group2-web",
            "iss": "group2-academy",
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "user_metadata": {"full_name": "Portal Admin"},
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


def test_admin_dashboard_uses_database_counts_and_status_groups(app: Any) -> None:
    with app.app_context():
        db.session.add_all(
            [
                User(
                    identity_id="admin-uid",
                    email="admin@example.com",
                    role="admin",
                    is_active=True,
                ),
                User(
                    identity_id="inactive-uid",
                    email="inactive@example.com",
                    role="student",
                    is_active=False,
                ),
            ]
        )
        db.session.commit()

        result = _service(app).dashboard()

        assert result["statistics"]["users"] == 2
        assert result["statistics"]["active_users"] == 1
        assert result["statistics"]["lessons_awaiting_review"] == 0
        assert result["content_status"]["lessons"] == {}


def test_user_search_pagination_and_update_are_audited(app: Any) -> None:
    with app.app_context():
        first = User(
            identity_id="student-uid",
            email="student.one@example.com",
            full_name="Student One",
            role="student",
        )
        User(
            identity_id="admin-uid",
            email="admin@example.com",
            role="admin",
        )
        db.session.add_all(
            [
                first,
                User(
                    identity_id="student-two",
                    email="student.two@example.com",
                    full_name="Student Two",
                    role="student",
                ),
            ]
        )
        db.session.commit()
        service = _service(app)

        page = service.list_users(
            query="student",
            role="student",
            active=True,
            page=1,
            page_size=1,
        )
        assert page["pagination"] == {"page": 1, "page_size": 1, "total": 2, "pages": 2}

        updated = service.update_user(
            str(first.id),
            UserUpdateRequest(role="teacher"),
            "admin-actor",
        )
        assert updated["role"] == "teacher"
        assert db.session.query(AdminAuditLog).count() == 1


def test_settings_are_allowlisted_persisted_and_audited(app: Any) -> None:
    with app.app_context():
        service = _service(app)
        assert service.get_settings()["settings"]["lesson_generation_enabled"] is True

        result = service.update_settings(
            {"lesson_generation_enabled": False},
            "admin-actor",
        )

        assert result["settings"]["lesson_generation_enabled"] is False
        setting = db.session.get(PortalSetting, "lesson_generation_enabled")
        assert setting is not None and setting.value is False
        assert db.session.query(AdminAuditLog).one().action == "settings.updated"


def test_user_management_api_denies_student_role(client: Any, auth_headers: dict[str, str]) -> None:
    response = client.get("/api/v1/admin/portal/users", headers=auth_headers)
    assert response.status_code == 403


def test_admin_management_api_returns_real_paged_users(client: Any, app: Any) -> None:
    with app.app_context():
        db.session.add(
            User(
                identity_id="portal-admin",
                email="portal-admin@example.com",
                role="admin",
                is_active=True,
            )
        )
        db.session.commit()

    response = client.get(
        "/api/v1/admin/portal/users?page=1&page_size=5",
        headers=_admin_headers(app),
    )

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["pagination"]["total"] == 1
    assert data["users"][0]["email"] == "portal-admin@example.com"
