"""Revision, bookmarks, current affairs, content reviews and audit log ORM models."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db_models.base import CanonicalBase, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class RevisionTask(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "revision_tasks"

    profile_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    syllabus_topic_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("syllabus_topics.id", ondelete="CASCADE"), nullable=False
    )
    lesson_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True
    )
    quiz_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("quizzes.id", ondelete="SET NULL"), nullable=True
    )
    task_type: Mapped[str] = mapped_column(String(20), nullable=False, default="revise")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    ease_factor: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False, default=2.5)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Bookmark(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "bookmarks"
    __table_args__ = (UniqueConstraint("profile_id", "entity_type", "entity_id"),)

    profile_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(24), nullable=False)
    entity_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class CurrentAffair(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "current_affairs"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    summary_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False, default="other")
    relevant_exam: Mapped[str] = mapped_column(String(16), nullable=False, default="both")
    language: Mapped[str] = mapped_column(String(4), nullable=False, default="both")
    source_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_on: Mapped[date] = mapped_column(Date, nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    approved_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )


class ContentReview(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "content_reviews"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", "reviewer_id"),
        CheckConstraint(
            "decision = 'pending' OR reviewed_at IS NOT NULL", name="ck_review_decided_at"
        ),
    )

    entity_type: Mapped[str] = mapped_column(String(24), nullable=False)
    entity_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    """Append-only: authenticated clients have SELECT only; writes use service_role."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_occurred", "occurred_at"),)

    actor_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    old_values: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    new_values: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


__all__ = ["AuditLog", "Bookmark", "ContentReview", "CurrentAffair", "RevisionTask"]
