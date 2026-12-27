"""Canonical identity, roles and notification ORM models (public schema)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db_models.base import CanonicalBase, TimestampMixin, UUIDPrimaryKeyMixin


class Role(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    can_approve_content: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_publish_content: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_manage_users: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_manage_syllabus: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_review_ai_lessons: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Profile(TimestampMixin, CanonicalBase):
    """Profile keyed 1:1 to Supabase Auth (auth.users.id). No password column exists."""

    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("auth.users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("roles.id"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(2), nullable=False, default="en")
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "notifications"

    recipient_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="system")
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationSyllabusVersion(TimestampMixin, CanonicalBase):
    """Many-to-many: one notification can announce multiple syllabus versions."""

    __tablename__ = "notification_syllabus_versions"

    notification_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True
    )
    syllabus_version_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("syllabus_versions.id", ondelete="CASCADE"),
        primary_key=True,
    )


__all__ = ["Notification", "NotificationSyllabusVersion", "Profile", "Role"]
