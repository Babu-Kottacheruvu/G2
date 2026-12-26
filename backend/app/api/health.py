"""Health-check routes under /api/v1/health."""

from __future__ import annotations

from flask import Blueprint, Response, current_app

from app.common.health import check_database
from app.common.responses import success_response

health_bp = Blueprint("health", __name__)


@health_bp.get("/live")
def liveness() -> tuple[Response, int]:
    return success_response({"status": "ok"})


@health_bp.get("")
@health_bp.get("/")
def readiness() -> tuple[Response, int]:
    settings = current_app.config["SETTINGS"]
    database_ok = check_database()
    status = "ok" if database_ok else "degraded"
    return success_response(
        {
            "status": status,
            "app": settings.app_name,
            "version": settings.api_version,
            "environment": settings.flask_env,
            "checks": {"database": "ok" if database_ok else "unavailable"},
        },
        status_code=200 if database_ok else 503,
    )
