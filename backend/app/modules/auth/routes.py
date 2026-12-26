"""Authentication HTTP routes."""

from __future__ import annotations

from flask import Blueprint, Response, current_app, g

from app.common.responses import success_response
from app.modules.auth.dependencies import require_auth
from app.modules.users.service import UserService

auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/me")
@require_auth
def me() -> tuple[Response, int]:
    user_service: UserService = current_app.extensions["user_service"]
    user = user_service.get_or_create_from_claims(g.auth_claims)
    return success_response(user.to_dict())
