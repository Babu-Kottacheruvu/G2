"""Supabase JWT verification helpers."""

from __future__ import annotations

from typing import Any

import jwt

from app.common.errors import UnauthorizedError
from app.config.settings import Settings


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify a Supabase access token using the project JWT secret (HS256)."""
    if not settings.supabase_jwt_secret:
        raise UnauthorizedError(
            "JWT verification is not configured on this server",
            code="auth_not_configured",
        )
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token", code="invalid_token") from exc
    return claims
