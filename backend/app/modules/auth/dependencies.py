"""Authentication decorators and request helpers."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar

from flask import current_app, g, request

from app.common.errors import UnauthorizedError
from app.modules.auth.service import AuthService

F = TypeVar("F", bound=Callable[..., Any])


def extract_bearer_token() -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthorizedError("Missing or malformed Authorization header")
    return token.strip()


def require_auth(func: F) -> F:
    """Verify the Supabase access token and expose claims on `g.auth_claims`."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        auth_service: AuthService = current_app.extensions["auth_service"]
        g.auth_claims = auth_service.verify_access_token(extract_bearer_token())
        return func(*args, **kwargs)

    return wrapper  # type: ignore[return-value]
