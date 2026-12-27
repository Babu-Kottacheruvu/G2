"""Persistent models for official APPSC notification extraction and syllabus publication.

Portable across PostgreSQL (canonical tables from migration 009) and SQLite (local dev/tests).
All identifiers are stable UUID strings reused when a reviewed draft is published.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.extensions.database import db

JSONColumn = JSON().with_variant(JSONB(), "postgresql")
# Canonical PostgreSQL profiles use UUID ids; SQLite dev uses integer user ids.
ProfileId = Uuid(as_uuid=False).with_variant(String(64), "sqlite")


def new_uuid() -> str:
    return str(uuid.uuid4())


class TimestampMixin:
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class OfficialNotification(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "official_notifications"

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    notification_number = db.Column(String(80), nullable=True, index=True)
    notification_date = db.Column(Date, nullable=True)
    examination_name = db.Column(String(255), nullable=True)
    exam_year = db.Column(Integer, nullable=True)
    issuing_authority = db.Column(String(120), nullable=False, default="APPSC")
    title = db.Column(String(255), nullable=False)
    original_filename = db.Column(String(255), nullable=False)
    storage_bucket = db.Column(String(120), nullable=False)
    storage_path = db.Column(String(500), nullable=False)
    file_size_bytes = db.Column(Integer, nullable=False)
    file_sha256 = db.Column(String(64), nullable=False)
    page_count = db.Column(Integer, nullable=False, default=0)
    status = db.Column(
        String(24),
        nullable=False,
        default="uploaded",
        index=True,
    )
    revision_of_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_notifications.id", ondelete="SET NULL"),
        nullable=True,
    )
    rejection_reason = db.Column(Text, nullable=True)
    uploaded_by = db.Column(ProfileId, nullable=False)
    reviewed_by = db.Column(ProfileId, nullable=True)
    reviewed_at = db.Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'extracting', 'extracted', "
            "'needs_review', 'approved', 'rejected')",
            name="ck_official_notifications_status",
        ),
    )


class OfficialNotificationPage(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "official_notification_pages"
    __table_args__ = (UniqueConstraint("notification_id", "page_number", name="uq_official_page"),)

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    notification_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("official_notifications.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    page_number = db.Column(Integer, nullable=False)
    raw_text = db.Column(Text, nullable=False, default="")
    normalized_text = db.Column(Text, nullable=False, default="")
    manual_transcription = db.Column(Text, nullable=True)
    extraction_method = db.Column(String(20), nullable=False)
    is_readable = db.Column(Boolean, nullable=False, default=True)
    char_count = db.Column(Integer, nullable=False, default=0)
    warnings = db.Column(JSONColumn, nullable=False, default=list)


class ExtractionRun(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "extraction_runs"

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    notification_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("official_notifications.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    status = db.Column(String(20), nullable=False, default="running")
    stage = db.Column(String(40), nullable=False, default="started")
    progress_percent = db.Column(Integer, nullable=False, default=0)
    classifier_model = db.Column(String(120), nullable=True)
    pages_processed = db.Column(Integer, nullable=False, default=0)
    error_message = db.Column(Text, nullable=True)
    summary = db.Column(JSONColumn, nullable=True)
    started_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    completed_at = db.Column(DateTime(timezone=True), nullable=True)


class SyllabusNode(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    """Editable staged hierarchy node with a stable UUID reused on publication."""

    __tablename__ = "syllabus_nodes"
    __table_args__ = (
        UniqueConstraint("notification_id", "node_type", "code", name="uq_draft_node_code"),
        CheckConstraint("parent_id IS NOT NULL OR node_type = 'stage'", name="ck_draft_root_stage"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    notification_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("official_notifications.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    parent_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("syllabus_nodes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    node_type = db.Column(String(20), nullable=False)
    code = db.Column(String(64), nullable=False)
    title = db.Column(String(500), nullable=False)
    official_wording = db.Column(Text, nullable=False)
    source_pages = db.Column(JSONColumn, nullable=False, default=list)
    source_excerpt = db.Column(Text, nullable=False, default="")
    display_order = db.Column(Integer, nullable=False, default=0)
    marks = db.Column(Numeric(8, 2), nullable=True)
    duration_minutes = db.Column(Integer, nullable=True)
    negative_marking = db.Column(String(500), nullable=True)
    node_metadata = db.Column("metadata", JSONColumn, nullable=True)
    is_ambiguous = db.Column(Boolean, nullable=False, default=False)
    ambiguity_note = db.Column(Text, nullable=True)


class ExtractionWarning(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "extraction_warnings"

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    notification_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("official_notifications.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    severity = db.Column(String(16), nullable=False)
    code = db.Column(String(64), nullable=False)
    message = db.Column(Text, nullable=False)
    page_numbers = db.Column(JSONColumn, nullable=False, default=list)
    node_id = db.Column(Uuid(as_uuid=False), nullable=True)
    is_resolved = db.Column(Boolean, nullable=False, default=False)
    resolved_by = db.Column(ProfileId, nullable=True)


class OfficialSyllabusVersion(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "official_syllabus_versions"

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    version_code = db.Column(String(120), nullable=False, unique=True)
    notification_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("official_notifications.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title = db.Column(String(255), nullable=False)
    notification_number = db.Column(String(80), nullable=True, index=True)
    notification_date = db.Column(Date, nullable=True)
    examination_name = db.Column(String(255), nullable=True)
    exam_year = db.Column(Integer, nullable=True)
    negative_marking_rules = db.Column(JSONColumn, nullable=False, default=list)
    status = db.Column(String(24), nullable=False, default="approved")
    is_current = db.Column(Boolean, nullable=False, default=False)
    approved_by = db.Column(ProfileId, nullable=False)
    approved_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    published_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class PublishedSyllabusNode(TimestampMixin, db.Model):  # type: ignore[name-defined, misc]
    """Immutable snapshot of an approved syllabus node; `id` equals the draft node UUID."""

    __tablename__ = "published_syllabus_nodes"
    __table_args__ = (
        UniqueConstraint("version_id", "node_type", "code", name="uq_published_node_code"),
        CheckConstraint(
            "parent_id IS NOT NULL OR node_type = 'stage'", name="ck_published_root_stage"
        ),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True)
    version_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("official_syllabus_versions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    parent_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("published_syllabus_nodes.id", ondelete="CASCADE"),
        nullable=True,
    )
    node_type = db.Column(String(20), nullable=False)
    code = db.Column(String(64), nullable=False)
    title = db.Column(String(500), nullable=False)
    official_wording = db.Column(Text, nullable=False)
    source_pages = db.Column(JSONColumn, nullable=False, default=list)
    source_excerpt = db.Column(Text, nullable=False, default="")
    display_order = db.Column(Integer, nullable=False, default=0)
    marks = db.Column(Numeric(8, 2), nullable=True)
    duration_minutes = db.Column(Integer, nullable=True)
    negative_marking = db.Column(String(500), nullable=True)
    node_metadata = db.Column("metadata", JSONColumn, nullable=True)
    is_ambiguous = db.Column(Boolean, nullable=False, default=False)
    ambiguity_note = db.Column(Text, nullable=True)


__all__ = [
    "ExtractionRun",
    "ExtractionWarning",
    "OfficialNotification",
    "OfficialNotificationPage",
    "OfficialSyllabusVersion",
    "PublishedSyllabusNode",
    "SyllabusNode",
    "new_uuid",
]
