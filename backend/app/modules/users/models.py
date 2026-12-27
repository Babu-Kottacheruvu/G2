"""User persistence model and authenticated identity DTO."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions.database import db

VALID_ROLES = frozenset({"student", "teacher", "admin"})
PERMISSION_KEYS = (
    "can_approve_content",
    "can_publish_content",
    "can_manage_users",
    "can_manage_syllabus",
    "can_review_ai_lessons",
)


def permissions_for_role(role: str) -> dict[str, bool]:
    """Default permission set used only by the local SQLite development fallback."""
    allowed = role == "admin"
    return {
        key: (role in {"admin", "teacher"} if key == "can_review_ai_lessons" else allowed)
        for key in PERMISSION_KEYS
    }


class User(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    supabase_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="student")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    def to_identity(self) -> UserIdentity:
        role = cast(str, self.role)
        return UserIdentity(
            id=cast(int, self.id),
            supabase_uid=cast(str, self.supabase_uid),
            email=cast(str, self.email),
            full_name=cast(str | None, self.full_name),
            role=role,
            permissions=permissions_for_role(role),
            is_active=cast(bool, self.is_active),
            created_at=cast(datetime, self.created_at),
        )

    def to_dict(self) -> dict[str, object]:
        return self.to_identity().to_dict()


@dataclass(frozen=True)
class UserIdentity:
    """Resolved identity from trusted DB records (SQLite dev or canonical profiles)."""

    id: int | str
    supabase_uid: str
    email: str
    full_name: str | None
    role: str
    is_active: bool
    created_at: datetime
    permissions: dict[str, bool] = field(default_factory=lambda: permissions_for_role("student"))

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "supabase_uid": self.supabase_uid,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "permissions": dict(self.permissions),
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
        }
