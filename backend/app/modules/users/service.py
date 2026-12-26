"""User domain service."""

from __future__ import annotations

from typing import Any

from app.common.errors import UnauthorizedError, ValidationError
from app.modules.users.models import VALID_ROLES, User
from app.modules.users.repository import UserRepository


class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    def get_or_create_from_claims(self, claims: dict[str, Any]) -> User:
        """Synchronize an authenticated Supabase identity with the local user record."""
        uid = claims.get("sub")
        if not isinstance(uid, str) or not uid:
            raise UnauthorizedError("Token is missing a subject claim", code="invalid_token")

        existing = self._repository.get_by_supabase_uid(uid)
        if existing is not None:
            return existing

        email = claims.get("email")
        if not isinstance(email, str) or not email:
            raise ValidationError(
                "Authenticated user must have an email claim", code="missing_email"
            )

        app_metadata = claims.get("app_metadata")
        user_metadata = claims.get("user_metadata")
        raw_role = (
            app_metadata.get("role", "student") if isinstance(app_metadata, dict) else "student"
        )
        role = raw_role if isinstance(raw_role, str) and raw_role in VALID_ROLES else "student"
        full_name = user_metadata.get("full_name") if isinstance(user_metadata, dict) else None

        return self._repository.add(
            User(
                supabase_uid=uid,
                email=email,
                full_name=full_name if isinstance(full_name, str) else None,
                role=role,
            )
        )
