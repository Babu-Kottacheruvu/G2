"""Authentication foundation tests."""

from __future__ import annotations

from flask.testing import FlaskClient


def test_me_requires_bearer_token(client: FlaskClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"


def test_me_rejects_invalid_token(client: FlaskClient) -> None:
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "invalid_token"


def test_me_creates_and_reuses_user(client: FlaskClient, auth_headers: dict[str, str]) -> None:
    first = client.get("/api/v1/auth/me", headers=auth_headers)
    assert first.status_code == 200
    user = first.get_json()["data"]
    assert user["email"] == "student@example.com"
    assert user["role"] == "student"
    assert user["full_name"] == "Test Student"

    second = client.get("/api/v1/auth/me", headers=auth_headers)
    assert second.status_code == 200
    assert second.get_json()["data"]["id"] == user["id"]
