"""Persistence models for generated lesson jobs, drafts, and approved references."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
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
from app.modules.official_syllabus.models import ProfileId
from app.modules.teachers.models import JSONColumn, new_uuid


class ApprovedLessonReference(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "approved_lesson_references"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('book', 'government_doc', 'website', 'other')",
            name="ck_lesson_reference_source_type",
        ),
        Index("ix_lesson_reference_approved", "is_approved", "updated_at"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    title = db.Column(String(255), nullable=False)
    source_type = db.Column(String(24), nullable=False)
    authors = db.Column(String(255), nullable=True)
    url = db.Column(Text, nullable=True)
    content = db.Column(Text, nullable=False)
    pages = db.Column(JSONColumn, nullable=False, default=dict)
    language_code = db.Column(String(2), nullable=True)
    is_approved = db.Column(Boolean, nullable=False, default=False, index=True)
    created_by = db.Column(ProfileId, nullable=False)
    approved_by = db.Column(ProfileId, nullable=True)
    approved_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class LessonGenerationJob(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "lesson_generation_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_lesson_generation_job_status",
        ),
        Index("ix_lesson_generation_job_status", "status", "created_at"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    topic_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    teacher_persona_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("ai_teacher_personas.id", ondelete="SET NULL"),
        nullable=True,
    )
    request_payload = db.Column(JSONColumn, nullable=False)
    status = db.Column(String(16), nullable=False, default="queued")
    generated_lesson_id = db.Column(Uuid(as_uuid=False), nullable=True)
    error_code = db.Column(String(64), nullable=True)
    error_message = db.Column(Text, nullable=True)
    model_name = db.Column(String(120), nullable=True)
    prompt_tokens = db.Column(Integer, nullable=False, default=0)
    completion_tokens = db.Column(Integer, nullable=False, default=0)
    estimated_cost_usd = db.Column(Float, nullable=True)
    attempt_count = db.Column(Integer, nullable=False, default=0)
    cached = db.Column(Boolean, nullable=False, default=False)
    created_by = db.Column(ProfileId, nullable=False)
    started_at = db.Column(DateTime(timezone=True), nullable=True)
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


class GeneratedLesson(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "generated_lessons"
    __table_args__ = (
        UniqueConstraint(
            "syllabus_version_id",
            "topic_id",
            "version_number",
            name="uq_generated_lesson_version",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'approved', 'published', 'rejected', 'archived')",
            name="ck_generated_lesson_status",
        ),
        Index(
            "ux_generated_lesson_current",
            "syllabus_version_id",
            "topic_id",
            unique=True,
            sqlite_where=text("is_current = 1"),
            postgresql_where=text("is_current"),
        ),
        Index("ix_generated_lesson_review", "status", "updated_at"),
        Index("ix_generated_lesson_fingerprint", "generation_fingerprint"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    topic_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    subject_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    teacher_persona_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("ai_teacher_personas.id", ondelete="SET NULL"),
        nullable=True,
    )
    generation_job_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("lesson_generation_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    version_number = db.Column(Integer, nullable=False)
    content = db.Column(JSONColumn, nullable=False)
    traceability = db.Column(JSONColumn, nullable=False, default=dict)
    source_catalog = db.Column(JSONColumn, nullable=False, default=list)
    status = db.Column(String(24), nullable=False, default="pending_review")
    workflow_state = db.Column(String(24), nullable=False, default="GENERATED")
    is_current = db.Column(Boolean, nullable=False, default=False)
    generation_fingerprint = db.Column(String(64), nullable=False)
    prompt_version = db.Column(String(80), nullable=False)
    model_name = db.Column(String(120), nullable=False)
    prompt_tokens = db.Column(Integer, nullable=False, default=0)
    completion_tokens = db.Column(Integer, nullable=False, default=0)
    estimated_cost_usd = db.Column(Float, nullable=True)
    review_note = db.Column(Text, nullable=True)
    created_by = db.Column(ProfileId, nullable=False)
    approved_by = db.Column(ProfileId, nullable=True)
    approved_at = db.Column(DateTime(timezone=True), nullable=True)
    published_at = db.Column(DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


__all__ = ["ApprovedLessonReference", "GeneratedLesson", "LessonGenerationJob"]
