"""Authentication decorators and request helpers."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar

from flask import current_app, g, request

from app.common.errors import ForbiddenError, UnauthorizedError
from app.modules.auth.service import AuthService
from app.modules.users.models import PERMISSION_KEYS, VALID_ROLES
from app.modules.users.service import UserService

F = TypeVar("F", bound=Callable[..., Any])


def extract_bearer_token() -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthorizedError("Missing or malformed Authorization header")
    return token.strip()


def require_auth(func: F) -> F:
    """Verify Supabase access token and load the trusted local user record."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        auth_service: AuthService = current_app.extensions["auth_service"]
        user_service: UserService = current_app.extensions["user_service"]
        claims = auth_service.verify_access_token(extract_bearer_token())
        g.auth_claims = claims
        g.current_user = user_service.get_or_create_from_claims(claims)
        return func(*args, **kwargs)

    return wrapper  # type: ignore[return-value]


def require_roles(*roles: str) -> Callable[[F], F]:
    """Authorize access based on trusted DB role (never frontend-supplied role)."""
    unknown = set(roles) - VALID_ROLES
    if unknown:
        raise ValueError(f"Unknown roles configured: {sorted(unknown)}")

    def decorator(func: F) -> F:
        @wraps(func)
        @require_auth
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = g.current_user
            if user.role not in roles:
                raise ForbiddenError("You do not have access to this resource")
            return func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator


def require_permission(permission: str) -> Callable[[F], F]:
    """Authorize a specific permission loaded from trusted DB role records."""
    if permission not in PERMISSION_KEYS:
        raise ValueError(f"Unknown permission: {permission}")

    def decorator(func: F) -> F:
        @wraps(func)
        @require_auth
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            permissions = getattr(g.current_user, "permissions", {})
            if not permissions.get(permission, False):
                raise ForbiddenError("You do not have permission for this action")
            return func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
