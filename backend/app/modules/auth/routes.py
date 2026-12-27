"""Authentication HTTP routes.

Identity operations (sign-up/sign-in/password reset/email verification) are handled by
Supabase Auth on the client. This API validates Supabase JWTs and exposes the trusted
local role/profile used for authorization.
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, g, request

from app.common.responses import success_response
from app.config.settings import Settings
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_auth, require_permission, require_roles

auth_bp = Blueprint("auth", __name__)


def _auth_rate_limit() -> str:
    settings: Settings = current_app.config["SETTINGS"]
    return settings.auth_rate_limit


@auth_bp.get("/me")
@limiter.limit("60 per minute")  # session restore + user sync can be frequent
@require_auth
def me() -> tuple[Response, int]:
    # `g.current_user` is loaded from the trusted DB by require_auth.
    return success_response(g.current_user.to_dict())


@auth_bp.post("/session")
@limiter.limit(_auth_rate_limit)
@require_auth
def session() -> tuple[Response, int]:
    """Explicit session check endpoint used by clients after sign-in/refresh."""
    return success_response({"user": g.current_user.to_dict(), "session": "active"})


@auth_bp.post("/logout")
@limiter.limit(_auth_rate_limit)
@require_auth
def logout() -> tuple[Response, int]:
    """Server-side logout acknowledgement.

    Supabase access tokens are stateless JWTs; actual revocation is performed by
    Supabase (signOut / admin revoke). The client must also clear its local session.
    """
    payload = request.get_json(silent=True) or {}
    _ = payload  # no server-side token storage
    return success_response({"logged_out": True})


@auth_bp.get("/admin/ping")
@limiter.limit(_auth_rate_limit)
@require_roles("admin")
@require_permission("can_manage_users")
def admin_ping() -> tuple[Response, int]:
    return success_response({"ok": True})
