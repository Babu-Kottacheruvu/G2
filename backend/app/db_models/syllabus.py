"""Versioned syllabus hierarchy ORM models."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db_models.base import CanonicalBase, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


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


class SyllabusTopic(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "syllabus_topics"
    __table_args__ = (
        UniqueConstraint("unit_id", "topic_number", name="uq_topics_unit_number"),
        UniqueConstraint("unit_id", "code", name="uq_topics_unit_code"),
        UniqueConstraint("subject_id", "id", name="uq_topics_subject_id"),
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


__all__ = ["Subject", "SyllabusTopic", "SyllabusUnit", "SyllabusVersion"]
