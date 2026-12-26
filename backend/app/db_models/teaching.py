"""Teachers, assignments, bilingual lessons, progress and schedules ORM models."""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db_models.base import CanonicalBase, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Teacher(TimestampMixin, CanonicalBase):
    __tablename__ = "teachers"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    bio_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    qualification: Mapped[str | None] = mapped_column(String(255), nullable=True)
    specialties: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, default=list)
    years_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hourly_rate: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    availability: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class TeacherAssignment(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "teacher_assignments"
    __table_args__ = (UniqueConstraint("teacher_id", "subject_id", "cohort", "academic_year"),)

    teacher_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    cohort: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="primary")
    academic_year: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assigned_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )


class Lesson(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    """Every lesson must map to at least one syllabus topic via NOT NULL FKs."""

    __tablename__ = "lessons"
    __table_args__ = (
        ForeignKeyConstraint(
            ["subject_id", "syllabus_topic_id"],
            ["syllabus_topics.subject_id", "syllabus_topics.id"],
            name="fk_lessons_topic_subject",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["syllabus_version_id", "subject_id"],
            ["subjects.syllabus_version_id", "subjects.id"],
            name="fk_lessons_subject_version",
            ondelete="RESTRICT",
        ),
    )

    syllabus_topic_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    subject_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    syllabus_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    teacher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(4), nullable=False, default="both")
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    approved_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )


class LessonSection(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "lesson_sections"
    __table_args__ = (UniqueConstraint("lesson_id", "language_code", "section_number"),)

    lesson_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False
    )
    language_code: Mapped[str] = mapped_column(String(2), nullable=False)
    section_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    section_type: Mapped[str] = mapped_column(String(20), nullable=False, default="text")
    media_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class LessonReference(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "lesson_references"

    lesson_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    authors: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False, default="book")
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pages: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class LessonProgress(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "lesson_progress"
    __table_args__ = (
        CheckConstraint("percent_complete BETWEEN 0 AND 100", name="ck_progress_percent"),
        Index("ix_lesson_progress_profile", "profile_id", "status", "updated_at"),
    )

    profile_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    lesson_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False
    )
    section_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lesson_sections.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_started")
    percent_complete: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    last_position_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LessonSchedule(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    """One active class per day within each (learning_path, cohort) pair."""

    __tablename__ = "lesson_schedules"
    __table_args__ = (
        UniqueConstraint(
            "lesson_id", "cohort", "learning_path", "scheduled_date", "session_number"
        ),
        CheckConstraint(
            "end_time IS NULL OR start_time IS NULL OR end_time > start_time",
            name="ck_schedule_times",
        ),
    )

    lesson_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False
    )
    cohort: Mapped[str] = mapped_column(String(64), nullable=False)
    learning_path: Mapped[str] = mapped_column(String(64), nullable=False)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    session_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")
    teacher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True
    )
    meeting_url: Mapped[str | None] = mapped_column(Text, nullable=True)


__all__ = [
    "Lesson",
    "LessonProgress",
    "LessonReference",
    "LessonSchedule",
    "LessonSection",
    "Teacher",
    "TeacherAssignment",
]
