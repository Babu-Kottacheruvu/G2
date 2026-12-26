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


@pytest.fixture()
def app() -> Generator[Flask, None, None]:
    settings = Settings(
        flask_env="testing",
        secret_key="test-secret-key",
        supabase_jwt_secret="test-supabase-jwt-secret",
        database_url="sqlite:///:memory:",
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
    token = jwt.encode(
        {
            "sub": "test-user-001",
            "email": "student@example.com",
            "aud": "authenticated",
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "app_metadata": {"role": "student"},
            "user_metadata": {"full_name": "Test Student"},
        },
        app.config["SETTINGS"].supabase_jwt_secret,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}
