"""Versioned syllabus hierarchy ORM models."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db_models.base import CanonicalBase, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONColumn = JSON().with_variant(JSONB(), "postgresql")


class SyllabusVersion(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_versions"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    exam_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    approved_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )
    # Added in migration 009 for official-notification provenance.
    official_notification_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    notification_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notification_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    examination_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    negative_marking_rules: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)


class SyllabusStage(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_stages"
    __table_args__ = (
        UniqueConstraint("syllabus_version_id", "code", name="uq_stage_version_code"),
    )

    syllabus_version_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("syllabus_versions.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_pages: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class SyllabusPaper(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_papers"
    __table_args__ = (
        UniqueConstraint("stage_id", "code", name="uq_paper_stage_code"),
        ForeignKeyConstraint(
            ["syllabus_version_id", "stage_id"],
            ["syllabus_stages.syllabus_version_id", "syllabus_stages.id"],
            name="fk_papers_stage_version",
            ondelete="CASCADE",
        ),
    )

    stage_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    syllabus_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    marks: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    negative_marking: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_pages: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Subject(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("syllabus_version_id", "code", name="uq_subjects_version_code"),
        UniqueConstraint("syllabus_version_id", "id", name="uq_subjects_version_id"),
    )

    syllabus_version_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("syllabus_versions.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    paper_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    subject_group: Mapped[str] = mapped_column(String(16), nullable=False, default="both")
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Added in migration 009.
    stage_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    paper_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    source_pages: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)
    official_wording: Mapped[str | None] = mapped_column(Text, nullable=True)


class SyllabusUnit(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_units"
    __table_args__ = (
        UniqueConstraint("subject_id", "unit_number", name="uq_units_subject_number"),
        UniqueConstraint("subject_id", "code", name="uq_units_subject_code"),
        UniqueConstraint("subject_id", "id", name="uq_units_subject_id"),
        UniqueConstraint("syllabus_version_id", "id", name="uq_units_version_id"),
        ForeignKeyConstraint(
            ["syllabus_version_id", "subject_id"],
            ["subjects.syllabus_version_id", "subjects.id"],
            name="fk_units_subject_version",
            ondelete="CASCADE",
        ),
    )

    subject_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    syllabus_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    unit_number: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    weightage_percent: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Added in migration 009.
    source_pages: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)
    official_wording: Mapped[str | None] = mapped_column(Text, nullable=True)


class SyllabusTopic(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_topics"
    __table_args__ = (
        UniqueConstraint("unit_id", "topic_number", name="uq_topics_unit_number"),
        UniqueConstraint("unit_id", "code", name="uq_topics_unit_code"),
        UniqueConstraint("subject_id", "id", name="uq_topics_subject_id"),
        UniqueConstraint("syllabus_version_id", "id", name="uq_topics_version_id"),
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name="ck_topics_difficulty"),
        ForeignKeyConstraint(
            ["syllabus_version_id", "unit_id"],
            ["syllabus_units.syllabus_version_id", "syllabus_units.id"],
            name="fk_topics_unit_version",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["subject_id", "unit_id"],
            ["syllabus_units.subject_id", "syllabus_units.id"],
            name="fk_topics_unit_subject",
            ondelete="CASCADE",
        ),
    )

    unit_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    subject_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    syllabus_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    topic_number: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    weightage_percent: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    estimated_hours: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_high_yield: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Added in migration 009.
    source_pages: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)
    official_wording: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_ambiguous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ambiguity_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class SyllabusSubtopic(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_subtopics"
    __table_args__ = (
        UniqueConstraint("topic_id", "subtopic_number", name="uq_subtopics_topic_number"),
        UniqueConstraint("topic_id", "code", name="uq_subtopics_topic_code"),
        ForeignKeyConstraint(
            ["syllabus_version_id", "topic_id"],
            ["syllabus_topics.syllabus_version_id", "syllabus_topics.id"],
            name="fk_subtopics_topic_version",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["subject_id", "topic_id"],
            ["syllabus_topics.subject_id", "syllabus_topics.id"],
            name="fk_subtopics_topic_subject",
            ondelete="CASCADE",
        ),
    )

    topic_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    subject_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    syllabus_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    subtopic_number: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    official_wording: Mapped[str] = mapped_column(Text, nullable=False)
    source_pages: Mapped[Any] = mapped_column(JSONColumn, nullable=False, default=list)
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_ambiguous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ambiguity_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


__all__ = [
    "Subject",
    "SyllabusPaper",
    "SyllabusStage",
    "SyllabusSubtopic",
    "SyllabusTopic",
    "SyllabusUnit",
    "SyllabusVersion",
]
