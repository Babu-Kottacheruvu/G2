"""Pytest fixtures for the Flask API."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.auth.models import AuthSession


@pytest.fixture()
def app() -> Generator[Flask, None, None]:
    settings = Settings(
        flask_env="testing",
        secret_key="test-secret-key",
        database_url="sqlite:///:memory:",
        supabase_url=None,
        supabase_service_role_key=None,
        groq_api_key=None,
        log_format="console",
    )
    application = create_app(settings)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture()
def auth_headers(app: Flask) -> dict[str, str]:
    now = datetime.now(UTC)
    session_id = "00000000-0000-4000-8000-000000000001"
    token = jwt.encode(
        {
            "sub": "test-user-001",
            "jti": session_id,
            "email": "student@example.com",
            "aud": "group2-web",
            "iss": "group2-academy",
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "app_metadata": {"role": "student"},
            "user_metadata": {"full_name": "Test Student"},
        },
        app.config["SETTINGS"].secret_key,
        algorithm="HS256",
    )
    with app.app_context():
        db.session.add(
            AuthSession(
                session_id=session_id,
                identity_id="test-user-001",
                expires_at=now + timedelta(minutes=15),
                created_at=now,
            )
        )
        db.session.commit()
    return {"Authorization": f"Bearer {token}"}
