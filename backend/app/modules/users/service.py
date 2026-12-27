"""User domain service.

Loads the application role from trusted database records. Never trusts a role
supplied by the frontend; self-registered identities default to `student`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.common.errors import ForbiddenError, UnauthorizedError, ValidationError
from app.extensions.database import db
from app.modules.users.models import PERMISSION_KEYS, VALID_ROLES, User, UserIdentity
from app.modules.users.repository import UserRepository


class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    def get_or_create_from_claims(self, claims: dict[str, Any]) -> UserIdentity:
        """Resolve an authenticated Supabase identity to a trusted local user record."""
        uid = claims.get("sub")
        if not isinstance(uid, str) or not uid:
            raise UnauthorizedError("Token is missing a subject claim", code="invalid_token")

        # Prefer canonical Postgres identity tables when they are present/mapped.
        canonical = self._resolve_canonical_profile(claims)
        if canonical is not None:
            return canonical

        existing = self._repository.get_by_supabase_uid(uid)
        if existing is not None:
            if not existing.is_active:
                raise ForbiddenError("Account is disabled", code="account_disabled")
            return self._sync_profile(existing, claims).to_identity()

        email = claims.get("email")
        if not isinstance(email, str) or not email:
            raise ValidationError(
                "Authenticated user must have an email claim", code="missing_email"
            )

        # Privilege escalation guard: never trust frontend-supplied role.
        # New identities are always created as students; admins promote via trusted DB flows.
        full_name = self._extract_full_name(claims)
        user = self._repository.get_by_email(email)
        if user is not None:
            # Link an existing trusted DB record (e.g. pre-provisioned teacher/admin) to UID.
            user.supabase_uid = uid
            if full_name and not user.full_name:
                user.full_name = full_name
            if not user.is_active:
                raise ForbiddenError("Account is disabled", code="account_disabled")
            return self._repository.save(user).to_identity()

        return self._repository.add(
            User(
                supabase_uid=uid,
                email=email.lower(),
                full_name=full_name,
                role="student",
            )
        ).to_identity()

    def _resolve_canonical_profile(self, claims: dict[str, Any]) -> UserIdentity | None:
        """Resolve role from canonical `profiles` + `roles` (Supabase/Postgres).

        Returns None when canonical tables are not in use.
        """
        bind = db.session.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return None
        try:
            from app.db_models.identity import Profile, Role
        except Exception:
            return None

        uid = claims.get("sub")
        email = claims.get("email")
        if not isinstance(uid, str) or not isinstance(email, str) or not email:
            return None

        row = db.session.execute(
            select(Profile, Role).join(Role, Role.id == Profile.role_id).where(Profile.id == uid)
        ).first()
        full_name = self._extract_full_name(claims)
        if row is None:
            # Auto-provision as student profile when a Supabase-authenticated user exists
            # but no profile row was created (e.g. auth hook not installed in local PG).
            student_role = db.session.execute(
                select(Role).where(Role.code == "student")
            ).scalar_one_or_none()
            if student_role is None:
                return None
            profile = Profile(
                id=uid,
                role_id=student_role.id,
                email=email.lower(),
                full_name=full_name,
                is_active=True,
            )
            db.session.add(profile)
            db.session.commit()
            role = student_role
        else:
            profile, role = row
            if not profile.is_active or profile.deleted_at is not None:
                raise ForbiddenError("Account is disabled", code="account_disabled")
            changed = False
            if profile.email.lower() != email.lower():
                profile.email = email.lower()
                changed = True
            if full_name and not profile.full_name:
                profile.full_name = full_name
                changed = True
            if changed:
                db.session.add(profile)
                db.session.commit()

        role_code = role.code if role.code in VALID_ROLES else "student"
        permissions = {
            key: bool(getattr(role, key))
            for key in PERMISSION_KEYS
        }
        return UserIdentity(
            id=profile.id,
            supabase_uid=uid,
            email=email.lower(),
            full_name=full_name or profile.full_name,
            role=role_code,
            permissions=permissions,
            is_active=profile.is_active,
            created_at=profile.created_at,
        )

    @staticmethod
    def _extract_full_name(claims: dict[str, Any]) -> str | None:
        user_metadata = claims.get("user_metadata")
        if isinstance(user_metadata, dict):
            name = user_metadata.get("full_name") or user_metadata.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()[:255]
        return None

    def _sync_profile(self, user: User, claims: dict[str, Any]) -> User:
        changed = False
        email = claims.get("email")
        if isinstance(email, str) and email and email.lower() != user.email:
            user.email = email.lower()
            changed = True
        full_name = self._extract_full_name(claims)
        if full_name and not user.full_name:
            user.full_name = full_name
            changed = True
        # Never elevate role from token claims. Role changes happen only in trusted DB records.
        if user.role not in VALID_ROLES:
            user.role = "student"
            changed = True
        return self._repository.save(user) if changed else user
