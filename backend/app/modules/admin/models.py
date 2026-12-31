"""Persistence for admin portal settings and auditable content workflow history."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.dialects.postgresql import INET

from app.extensions.database import db
from app.modules.official_syllabus.models import JSONColumn, ProfileId, new_uuid


class PortalSetting(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "portal_settings"

    key = db.Column(String(80), primary_key=True)
    value = db.Column(JSONColumn, nullable=False)
    updated_by = db.Column(ProfileId, nullable=True)
    updated_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class ContentWorkflowEvent(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "content_workflow_events"
    __table_args__ = (
        Index("ix_content_workflow_entity", "entity_type", "entity_id", "created_at"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    entity_type = db.Column(String(32), nullable=False)
    entity_id = db.Column(Uuid(as_uuid=False), nullable=False)
    from_state = db.Column(String(24), nullable=False)
    to_state = db.Column(String(24), nullable=False)
    actor_id = db.Column(ProfileId, nullable=False)
    comments = db.Column(Text, nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class GeneratedLessonRevision(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "generated_lesson_revisions"
    __table_args__ = (
        Index("ix_generated_lesson_revision_history", "lesson_id", "revision_number"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    lesson_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("generated_lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision_number = db.Column(db.Integer, nullable=False)
    content = db.Column(JSONColumn, nullable=False)
    traceability = db.Column(JSONColumn, nullable=False)
    workflow_state = db.Column(String(24), nullable=False)
    review_note = db.Column(Text, nullable=True)
    actor_id = db.Column(ProfileId, nullable=False)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class AdminAuditLog(db.Model):  # type: ignore[name-defined, misc]
    """Portable mapper for the existing canonical audit_logs table."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_occurred", "occurred_at"),)

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    actor_id = db.Column(ProfileId, nullable=True)
    action = db.Column(String(64), nullable=False)
    entity_type = db.Column(String(40), nullable=True)
    entity_id = db.Column(Uuid(as_uuid=False), nullable=True)
    old_values = db.Column(JSONColumn, nullable=True)
    new_values = db.Column(JSONColumn, nullable=True)
    ip_address = db.Column(INET().with_variant(String(64), "sqlite"), nullable=True)
    user_agent = db.Column(Text, nullable=True)
    request_id = db.Column(Uuid(as_uuid=False), nullable=True)
    occurred_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


__all__ = [
    "AdminAuditLog",
    "ContentWorkflowEvent",
    "GeneratedLessonRevision",
    "PortalSetting",
]
