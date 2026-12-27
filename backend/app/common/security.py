"""Supabase JWT verification helpers.

Supports asymmetric JWKS verification (recommended for Supabase projects) with an
optional legacy HS256 shared-secret fallback for local/testing compatibility.
"""

from __future__ import annotations

from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError

from app.common.errors import UnauthorizedError
from app.config.settings import Settings

_JWKS_CLIENTS: dict[str, PyJWKClient] = {}
_ALLOWED_ALGORITHMS = ("RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "HS256")


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    client = _JWKS_CLIENTS.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5)
        _JWKS_CLIENTS[jwks_url] = client
    return client


def _expected_issuer(settings: Settings) -> str | None:
    if not settings.supabase_url:
        return None
    return f"{settings.supabase_url.rstrip('/')}/auth/v1"


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify a Supabase access token using trusted JWKS or configured secret."""
    if not settings.supabase_jwt_secret and not settings.supabase_url:
        raise UnauthorizedError(
            "JWT verification is not configured on this server",
            code="auth_not_configured",
        )

    issuer = _expected_issuer(settings)
    options = {
        "require": ["exp", "sub", "iat"],
        "verify_aud": True,
        "verify_iss": issuer is not None,
    }

    # Prefer JWKS (Supabase project signing keys / asymmetric). This validates the
    # signature using the trusted Supabase JWKS endpoint and enforces issuer/audience/exp.
    if settings.supabase_url:
        jwks_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        try:
            signing_key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token)
            header = jwt.get_unverified_header(token)
            alg = header.get("alg")
            if not isinstance(alg, str) or alg not in _ALLOWED_ALGORITHMS or alg == "HS256":
                raise UnauthorizedError("Invalid access token", code="invalid_token")
            claims: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience=settings.supabase_jwt_audience,
                issuer=issuer,
                options=options,
            )
            return claims
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("Access token has expired", code="token_expired") from exc
        except UnauthorizedError:
            raise
        except (PyJWKClientError, jwt.InvalidTokenError):
            # Fall through to explicit legacy secret only when configured.
            if not settings.supabase_jwt_secret:
                raise UnauthorizedError("Invalid access token", code="invalid_token") from None

    # Legacy/local HS256 fallback (only when a trusted shared secret is explicitly configured).
    if settings.supabase_jwt_secret:
        try:
            claims = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience=settings.supabase_jwt_audience,
                issuer=issuer,
                options={**options, "require": ["exp", "sub"]},
            )
            return claims
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("Access token has expired", code="token_expired") from exc
        except jwt.InvalidTokenError as exc:
            raise UnauthorizedError("Invalid access token", code="invalid_token") from exc

    raise UnauthorizedError("Invalid access token", code="invalid_token")
