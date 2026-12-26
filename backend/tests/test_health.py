"""Health-check endpoint tests."""

from __future__ import annotations

from flask.testing import FlaskClient


def test_liveness(client: FlaskClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.get_json()["data"] == {"status": "ok"}
    assert "X-Request-ID" in response.headers


def test_readiness_reports_database(client: FlaskClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["checks"]["database"] == "ok"
    assert body["data"]["version"] == "v1"
    assert body["request_id"]


def test_unknown_api_route_returns_structured_404(client: FlaskClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"
