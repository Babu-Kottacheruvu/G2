"""Authentication APIs for Google OAuth and email/password accounts."""

from __future__ import annotations

from flask import Blueprint, Response, current_app, g, request

from app.common.errors import ValidationError
from app.common.responses import success_response
from app.config.settings import Settings
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_auth, require_permission, require_roles
from app.modules.auth.service import AuthService

auth_bp = Blueprint("auth", __name__)


def _auth_rate_limit() -> str:
    settings: Settings = current_app.config["SETTINGS"]
    return settings.auth_rate_limit


def _payload() -> dict[str, object]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("A JSON request body is required")
    return data


def _required_string(data: dict[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{key} is required")
    return value.strip()


def _service() -> AuthService:
    return current_app.extensions["auth_service"]


@auth_bp.post("/register")
@limiter.limit(_auth_rate_limit)
def register() -> tuple[Response, int]:
    data = _payload()
    _service().register_password(
        _required_string(data, "full_name"),
        _required_string(data, "email"),
        _required_string(data, "password"),
    )
    return success_response({"verification_required": True}, message="Verification email sent")


@auth_bp.post("/login")
@limiter.limit(_auth_rate_limit)
def login() -> tuple[Response, int]:
    data = _payload()
    session = _service().password_login(
        _required_string(data, "email"),
        _required_string(data, "password"),
    )
    return success_response(session)


@auth_bp.get("/google/challenge")
@limiter.limit(_auth_rate_limit)
def google_challenge() -> tuple[Response, int]:
    return success_response({"nonce": _service().create_google_challenge()})


@auth_bp.post("/google")
@limiter.limit(_auth_rate_limit)
def google_login() -> tuple[Response, int]:
    data = _payload()
    return success_response(
        _service().google_login(
            _required_string(data, "credential"),
            _required_string(data, "nonce"),
        )
    )


@auth_bp.post("/verify-email")
@limiter.limit(_auth_rate_limit)
def verify_email() -> tuple[Response, int]:
    _service().verify_email(_required_string(_payload(), "token"))
    return success_response({"verified": True})


@auth_bp.post("/resend-verification")
@limiter.limit(_auth_rate_limit)
def resend_verification() -> tuple[Response, int]:
    _service().resend_verification(_required_string(_payload(), "email"))
    return success_response({"accepted": True})


@auth_bp.post("/forgot-password")
@limiter.limit(_auth_rate_limit)
def forgot_password() -> tuple[Response, int]:
    _service().request_password_reset(_required_string(_payload(), "email"))
    return success_response({"accepted": True})


@auth_bp.post("/reset-password")
@limiter.limit(_auth_rate_limit)
def reset_password() -> tuple[Response, int]:
    data = _payload()
    _service().reset_password(
        _required_string(data, "token"),
        _required_string(data, "password"),
    )
    return success_response({"password_reset": True})


@auth_bp.get("/me")
@limiter.limit("60 per minute")
@require_auth
def me() -> tuple[Response, int]:
    return success_response(g.current_user.to_dict())


@auth_bp.post("/session")
@limiter.limit(_auth_rate_limit)
@require_auth
def session() -> tuple[Response, int]:
    return success_response({"user": g.current_user.to_dict(), "session": "active"})


@auth_bp.post("/logout")
@limiter.limit(_auth_rate_limit)
@require_auth
def logout() -> tuple[Response, int]:
    session_id = g.auth_claims.get("jti")
    if isinstance(session_id, str):
        _service().logout(session_id)
    return success_response({"logged_out": True})


@auth_bp.get("/admin/ping")
@limiter.limit(_auth_rate_limit)
@require_roles("admin")
@require_permission("can_manage_users")
def admin_ping() -> tuple[Response, int]:
    return success_response({"ok": True})
