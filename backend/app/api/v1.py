"""API v1 blueprint aggregation."""

from __future__ import annotations

from flask import Blueprint, Flask

from app.api import health
from app.modules.auth import routes as auth_routes

api_v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")

api_v1_bp.register_blueprint(health.health_bp, url_prefix="/health")
api_v1_bp.register_blueprint(auth_routes.auth_bp, url_prefix="/auth")


def register_api(app: Flask) -> None:
    app.register_blueprint(api_v1_bp)
