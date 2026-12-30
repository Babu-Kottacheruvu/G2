"""Student revision schedules, review history, and persisted reminders."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)

from app.extensions.database import db
from app.modules.official_syllabus.models import ProfileId, new_uuid


class StudentRevisionTask(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "student_revision_tasks"
    __table_args__ = (
        CheckConstraint(
            "review_number BETWEEN 1 AND 5",
            name="ck_student_revision_review_number",
        ),
        CheckConstraint("interval_days >= 1", name="ck_student_revision_interval"),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high')",
            name="ck_student_revision_priority",
        ),
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'skipped')",
            name="ck_student_revision_status",
        ),
        Index(
            "ux_student_revision_pending_topic",
            "profile_id",
            "syllabus_version_id",
            "topic_node_id",
            unique=True,
            sqlite_where=text("status IN ('pending', 'in_progress')"),
            postgresql_where=text("status IN ('pending', 'in_progress')"),
        ),
        Index("ix_student_revision_due", "profile_id", "status", "due_at"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    profile_id = db.Column(ProfileId, nullable=False, index=True)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_node_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("published_syllabus_nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    schedule_entry_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("lesson_schedules.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_number = db.Column(Integer, nullable=False, default=1)
    interval_days = db.Column(Integer, nullable=False, default=1)
    due_at = db.Column(DateTime(timezone=True), nullable=False)
    started_at = db.Column(DateTime(timezone=True), nullable=True)
    priority = db.Column(String(16), nullable=False, default="medium")
    priority_score = db.Column(db.Numeric(7, 2), nullable=False, default=0)
    last_accuracy = db.Column(db.Numeric(5, 2), nullable=True)
    reason = db.Column(Text, nullable=False, default="scheduled review")
    status = db.Column(String(16), nullable=False, default="pending")
    completed_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class StudentRevisionReview(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "student_revision_reviews"
    __table_args__ = (
        CheckConstraint(
            "accuracy IS NULL OR (accuracy >= 0 AND accuracy <= 100)",
            name="ck_student_revision_review_accuracy",
        ),
        CheckConstraint(
            "duration_seconds BETWEEN 0 AND 14400",
            name="ck_student_revision_review_duration",
        ),
        Index("ix_student_revision_review_topic", "profile_id", "topic_node_id", "reviewed_at"),
        UniqueConstraint("task_id", name="uq_student_revision_review_task"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    profile_id = db.Column(ProfileId, nullable=False, index=True)
    task_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("student_revision_tasks.id", ondelete="RESTRICT"),
        nullable=False,
    )
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_node_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("published_syllabus_nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    assessment_attempt_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("assessment_attempts.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_number = db.Column(Integer, nullable=False)
    accuracy = db.Column(db.Numeric(5, 2), nullable=True)
    duration_seconds = db.Column(Integer, nullable=False, default=0)
    reviewed_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class StudentRevisionNotification(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "student_revision_notifications"
    __table_args__ = (
        UniqueConstraint("task_id", name="uq_student_revision_notification_task"),
        Index("ix_student_revision_notification_due", "profile_id", "scheduled_for", "read_at"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    profile_id = db.Column(ProfileId, nullable=False, index=True)
    task_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("student_revision_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    title = db.Column(String(255), nullable=False)
    body = db.Column(Text, nullable=False)
    scheduled_for = db.Column(DateTime(timezone=True), nullable=False)
    read_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


__all__ = [
    "StudentRevisionNotification",
    "StudentRevisionReview",
    "StudentRevisionTask",
]
