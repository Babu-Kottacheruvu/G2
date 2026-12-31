"""Google identity token verification and application access-token helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError

from app.common.errors import UnauthorizedError
from app.config.settings import Settings

_GOOGLE_JWKS = PyJWKClient(
    "https://www.googleapis.com/oauth2/v3/certs",
    cache_keys=True,
    lifespan=300,
    timeout=5,
)


def decode_google_id_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify a Google ID token and require a verified email address."""
    if not settings.google_client_id:
        raise UnauthorizedError(
            "Google authentication is not configured", code="auth_not_configured"
        )
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256":
            raise UnauthorizedError("Invalid Google credential", code="invalid_token")
        key = _GOOGLE_JWKS.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=["accounts.google.com", "https://accounts.google.com"],
            options={"require": ["exp", "sub", "email", "email_verified"]},
        )
    except UnauthorizedError:
        raise
    except (PyJWKClientError, jwt.InvalidTokenError) as exc:
        raise UnauthorizedError("Invalid Google credential", code="invalid_token") from exc

    if claims.get("email_verified") is not True:
        raise UnauthorizedError("Google account email is not verified", code="email_unverified")
    return claims


def create_access_token(
    identity_id: str,
    email: str,
    full_name: str | None,
    session_id: str,
    settings: Settings,
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": identity_id,
            "jti": session_id,
            "email": email,
            "user_metadata": {"full_name": full_name} if full_name else {},
            "iss": "group2-academy",
            "aud": "group2-web",
            "iat": now,
            "exp": now + timedelta(hours=12),
        },
        settings.secret_key,
        algorithm="HS256",
    )


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify an application-issued access token."""
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            settings.secret_key,
            algorithms=["HS256"],
            audience="group2-web",
            issuer="group2-academy",
            options={"require": ["exp", "sub", "jti", "iat", "email"]},
        )
        return claims
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token", code="invalid_token") from exc
