"""Authentication foundation tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.extensions.database import db
from app.modules.auth.models import AuthAccount, AuthSession
from app.modules.users.models import User


def _token(app: Flask, **overrides: object) -> str:
    now = datetime.now(UTC)
    session_id = f"session-{overrides.get('sub', 'test-user-001')}"
    payload: dict[str, object] = {
        "sub": "test-user-001",
        "jti": session_id,
        "email": "student@example.com",
        "aud": "group2-web",
        "iss": "group2-academy",
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "user_metadata": {"full_name": "Test Student"},
    }
    payload.update(overrides)
    token = jwt.encode(payload, app.config["SETTINGS"].secret_key, algorithm="HS256")
    expires_at = payload["exp"]
    if isinstance(expires_at, datetime) and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    with app.app_context():
        db.session.add(
            AuthSession(
                session_id=str(session_id),
                identity_id=str(payload["sub"]),
                expires_at=expires_at,
                created_at=now,
            )
        )
        db.session.commit()
    return token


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

    user = db.session.query(User).filter_by(identity_id="disabled-1").one()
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
    user = db.session.query(User).filter_by(identity_id="admin-1").one()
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
            "aud": "group2-web",
            "iss": "group2-academy",
            "iat": now,
            "exp": now + timedelta(minutes=15),
        }
        payload.update(claim_overrides)
        token = jwt.encode(
            payload,
            signing_secret or app.config["SETTINGS"].secret_key,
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
    admin = db.session.query(User).filter_by(identity_id="perm-admin").one()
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
        identity_id="preprovisioned-teacher",
        email="faculty@example.com",
        role="teacher",
    )
    db.session.add(user)
    db.session.commit()

    # Token claims student but the trusted DB record is a teacher.
    headers = _auth_headers(
        app,
        sub="new-google-identity",
        email="faculty@example.com",
        app_metadata={"role": "student"},
    )
    response = client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.get_json()["data"]["role"] == "teacher"


def test_auth_rate_limit_returns_429(app: Flask, client: FlaskClient) -> None:
    headers = _auth_headers(app, sub="rate-user", email="rate@example.com")
    statuses = [client.get("/api/v1/auth/me", headers=headers).status_code for _ in range(62)]
    assert statuses[:60] == [200] * 60
    assert 429 in statuses[60:]


def test_email_auth_verification_password_reset_and_session_revocation(
    app: Flask,
    client: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = app.config["SETTINGS"]
    settings.email_smtp_host = "smtp.example.test"
    settings.email_smtp_username = "sender"
    settings.email_smtp_password = "smtp-secret"
    settings.email_from_address = "academy@example.test"
    messages: list[EmailMessage] = []

    class FakeSMTP:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> FakeSMTP:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def starttls(self, **_kwargs: object) -> None:
            return None

        def login(self, *_args: object) -> None:
            return None

        def send_message(self, message: EmailMessage) -> None:
            messages.append(message)

    monkeypatch.setattr("app.modules.auth.service.smtplib.SMTP", FakeSMTP)
    created = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Email Student",
            "email": "EMAIL@example.com",
            "password": "valid-pass-9",
        },
    )
    assert created.status_code == 200
    with app.app_context():
        account = db.session.query(AuthAccount).filter_by(email="email@example.com").one()
        assert account.email_verified is False

    verification_token = parse_qs(urlparse(messages[-1].get_content().splitlines()[2]).query)[
        "token"
    ][0]
    verified = client.post("/api/v1/auth/verify-email", json={"token": verification_token})
    assert verified.status_code == 200
    signed_in = client.post(
        "/api/v1/auth/login",
        json={"email": "email@example.com", "password": "valid-pass-9"},
    )
    assert signed_in.status_code == 200
    token = signed_in.get_json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    active_session = client.post(
        "/api/v1/auth/login",
        json={"email": "email@example.com", "password": "valid-pass-9"},
    )
    active_token = active_session.get_json()["data"]["access_token"]
    reset_requested = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "email@example.com"},
    )
    assert reset_requested.status_code == 200
    reset_token = parse_qs(urlparse(messages[-1].get_content().splitlines()[2]).query)["token"][0]
    changed = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "password": "new-valid-pass-10"},
    )
    assert changed.status_code == 200
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {active_token}"},
    ).status_code == 401
    old_password = client.post(
        "/api/v1/auth/login",
        json={"email": "email@example.com", "password": "valid-pass-9"},
    )
    new_password = client.post(
        "/api/v1/auth/login",
        json={"email": "email@example.com", "password": "new-valid-pass-10"},
    )
    assert old_password.status_code == 401
    assert new_password.status_code == 200


def test_password_policy_rejects_extreme_length(app: Flask, client: FlaskClient) -> None:
    settings = app.config["SETTINGS"]
    settings.email_smtp_host = "smtp.example.test"
    settings.email_smtp_username = "sender"
    settings.email_smtp_password = "smtp-secret"
    settings.email_from_address = "academy@example.test"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Long Password",
            "email": "long-password@example.com",
            "password": f"A1{'x' * 256}",
        },
    )
    assert response.status_code == 422


def test_google_login_links_verified_google_account_and_keeps_database_role(
    app: Flask,
    client: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = app.config["SETTINGS"]
    settings.google_client_id = "google-web-client"
    challenge = client.get("/api/v1/auth/google/challenge")
    nonce = challenge.get_json()["data"]["nonce"]
    monkeypatch.setattr(
        "app.modules.auth.service.decode_google_id_token",
        lambda _credential, _settings: {
            "sub": "google-user-001",
            "email": "google@example.com",
            "email_verified": True,
            "name": "Google Student",
            "nonce": nonce,
        },
    )

    response = client.post(
        "/api/v1/auth/google",
        json={"credential": "verified-google-jwt", "nonce": nonce},
    )
    assert response.status_code == 200
    body = response.get_json()["data"]
    assert body["user"]["role"] == "student"
    assert body["user"]["email"] == "google@example.com"
    with app.app_context():
        account = db.session.query(AuthAccount).filter_by(email="google@example.com").one()
        assert account.google_subject == "google-user-001"
        assert account.email_verified is True
    replay = client.post(
        "/api/v1/auth/google",
        json={"credential": "verified-google-jwt", "nonce": nonce},
    )
    assert replay.status_code == 401
