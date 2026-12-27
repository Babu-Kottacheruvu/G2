"""Authentication foundation tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from flask import Flask
from flask.testing import FlaskClient

from app.extensions.database import db
from app.modules.users.models import User


def _token(app: Flask, **overrides: object) -> str:
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "sub": "test-user-001",
        "email": "student@example.com",
        "aud": "authenticated",
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "user_metadata": {"full_name": "Test Student"},
    }
    payload.update(overrides)
    return jwt.encode(payload, app.config["SETTINGS"].supabase_jwt_secret, algorithm="HS256")


def _auth_headers(app: Flask, **overrides: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(app, **overrides)}"}


def test_me_requires_bearer_token(client: FlaskClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"


def test_me_rejects_invalid_token(client: FlaskClient) -> None:
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "invalid_token"


def test_me_rejects_expired_token(app: Flask, client: FlaskClient) -> None:
    expired = _token(
        app,
        exp=datetime.now(UTC) - timedelta(minutes=5),
    )
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "token_expired"


def test_me_creates_student_and_ignores_frontend_role_claim(
    app: Flask, client: FlaskClient
) -> None:
    # Privilege escalation attempt: token claims admin role.
    headers = _auth_headers(
        app,
        sub="escalation-user",
        email="attacker@example.com",
        app_metadata={"role": "admin"},
        user_metadata={"full_name": "Attacker"},
    )
    response = client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 200
    user = response.get_json()["data"]
    assert user["email"] == "attacker@example.com"
    assert user["role"] == "student"
    assert user["full_name"] == "Attacker"


def test_me_reuses_existing_user(app: Flask, client: FlaskClient) -> None:
    headers = _auth_headers(app)
    first = client.get("/api/v1/auth/me", headers=headers)
    assert first.status_code == 200
    user = first.get_json()["data"]

    second = client.get("/api/v1/auth/me", headers=headers)
    assert second.status_code == 200
    assert second.get_json()["data"]["id"] == user["id"]


def test_disabled_user_is_forbidden(app: Flask, client: FlaskClient) -> None:
    headers = _auth_headers(app, sub="disabled-1", email="disabled@example.com")
    first = client.get("/api/v1/auth/me", headers=headers)
    assert first.status_code == 200

    user = db.session.query(User).filter_by(supabase_uid="disabled-1").one()
    user.is_active = False
    db.session.commit()

    second = client.get("/api/v1/auth/me", headers=headers)
    assert second.status_code == 403
    assert second.get_json()["error"]["code"] == "account_disabled"


def test_admin_route_requires_admin_role(app: Flask, client: FlaskClient) -> None:
    student_headers = _auth_headers(app, sub="student-1", email="s1@example.com")
    forbidden = client.get("/api/v1/auth/admin/ping", headers=student_headers)
    assert forbidden.status_code == 403

    admin_headers = _auth_headers(app, sub="admin-1", email="admin@example.com")
    # create as student first, then promote in trusted DB (simulates admin-managed role assignment)
    created = client.get("/api/v1/auth/me", headers=admin_headers)
    assert created.status_code == 200
    user = db.session.query(User).filter_by(supabase_uid="admin-1").one()
    user.role = "admin"
    db.session.commit()

    ok = client.get("/api/v1/auth/admin/ping", headers=admin_headers)
    assert ok.status_code == 200
    assert ok.get_json()["data"]["ok"] is True


def test_session_and_logout_endpoints(app: Flask, client: FlaskClient) -> None:
    headers = _auth_headers(app, sub="session-user", email="session@example.com")
    session_res = client.post("/api/v1/auth/session", headers=headers)
    assert session_res.status_code == 200
    body = session_res.get_json()["data"]
    assert body["session"] == "active"
    assert body["user"]["email"] == "session@example.com"

    logout_res = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_res.status_code == 200
    assert logout_res.get_json()["data"]["logged_out"] is True


def test_token_validation_rejects_wrong_audience_secret_and_subject(
    app: Flask, client: FlaskClient
) -> None:
    for claim_overrides, signing_secret in (
        ({"aud": "service_role"}, None),
        ({"sub": ""}, None),
        ({}, "wrong-secret"),
    ):
        now = datetime.now(UTC)
        payload: dict[str, object] = {
            "sub": "validation-user",
            "email": "validate@example.com",
            "aud": "authenticated",
            "iat": now,
            "exp": now + timedelta(minutes=15),
        }
        payload.update(claim_overrides)
        token = jwt.encode(
            payload,
            signing_secret or app.config["SETTINGS"].supabase_jwt_secret,
            algorithm="HS256",
        )
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


def test_permissions_reflect_trusted_role_records(app: Flask, client: FlaskClient) -> None:
    student_headers = _auth_headers(app, sub="perm-student", email="perm-student@example.com")
    student = client.get("/api/v1/auth/me", headers=student_headers).get_json()["data"]
    assert student["role"] == "student"
    assert not any(student["permissions"].values())

    admin_headers = _auth_headers(app, sub="perm-admin", email="perm-admin@example.com")
    assert client.get("/api/v1/auth/me", headers=admin_headers).status_code == 200
    admin = db.session.query(User).filter_by(supabase_uid="perm-admin").one()
    admin.role = "admin"
    db.session.commit()

    me = client.get("/api/v1/auth/me", headers=admin_headers).get_json()["data"]
    assert me["role"] == "admin"
    assert me["permissions"]["can_manage_users"] is True
    assert client.get("/api/v1/auth/admin/ping", headers=admin_headers).status_code == 200


def test_existing_trusted_role_is_preserved_when_linking_by_email(
    app: Flask, client: FlaskClient
) -> None:
    user = User(
        supabase_uid="preprovisioned-teacher",
        email="faculty@example.com",
        role="teacher",
    )
    db.session.add(user)
    db.session.commit()

    # Token claims student but the trusted DB record is a teacher.
    headers = _auth_headers(
        app,
        sub="new-supabase-uid",
        email="faculty@example.com",
        app_metadata={"role": "student"},
    )
    response = client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.get_json()["data"]["role"] == "teacher"


def test_auth_rate_limit_returns_429(app: Flask, client: FlaskClient) -> None:
    headers = _auth_headers(app, sub="rate-user", email="rate@example.com")
    statuses = [
        client.get("/api/v1/auth/me", headers=headers).status_code for _ in range(62)
    ]
    assert statuses[:60] == [200] * 60
    assert 429 in statuses[60:]
