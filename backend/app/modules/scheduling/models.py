"""Portable schedule persistence models shared by SQLite and PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    text,
)

from app.extensions.database import db
from app.modules.official_syllabus.models import new_uuid
from app.modules.teachers.models import JSONColumn

ProfileId = Uuid(as_uuid=False).with_variant(String(64), "sqlite")


class SyllabusTopicDependency(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "syllabus_topic_dependencies"
    __table_args__ = (
        UniqueConstraint(
            "syllabus_version_id",
            "topic_id",
            "depends_on_topic_id",
            name="uq_topic_dependency",
        ),
        CheckConstraint("topic_id <> depends_on_topic_id", name="ck_topic_not_self_dependent"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_id = db.Column(Uuid(as_uuid=False), nullable=False, index=True)
    depends_on_topic_id = db.Column(Uuid(as_uuid=False), nullable=False, index=True)
    created_by = db.Column(ProfileId, nullable=False)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class SyllabusSchedulePlan(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "syllabus_schedule_plans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_schedule_plan_status",
        ),
        CheckConstraint(
            "learning_start_date < exam_date",
            name="ck_schedule_plan_dates",
        ),
        Index(
            "ux_schedule_plan_current_path",
            "cohort",
            "learning_path",
            unique=True,
            sqlite_where=text("is_current = 1"),
            postgresql_where=text("is_current"),
        ),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    exam_date = db.Column(Date, nullable=False)
    learning_start_date = db.Column(Date, nullable=False)
    learning_path = db.Column(String(64), nullable=False, default="group2")
    cohort = db.Column(String(64), nullable=False, default="default")
    subject_priorities = db.Column(JSONColumn, nullable=False, default=dict)
    topic_overrides = db.Column(JSONColumn, nullable=False, default=list)
    conflicts = db.Column(JSONColumn, nullable=False, default=list)
    status = db.Column(String(16), nullable=False, default="draft")
    is_current = db.Column(Boolean, nullable=False, default=False)
    revision_of_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("syllabus_schedule_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by = db.Column(ProfileId, nullable=False)
    published_by = db.Column(ProfileId, nullable=True)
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


class ScheduledClass(db.Model):  # type: ignore[name-defined, misc]
    """Extension of canonical lesson_schedules for topic-backed syllabus classes."""

    __tablename__ = "lesson_schedules"
    __table_args__ = (
        CheckConstraint(
            "activity_type IN ('lesson', 'topic', 'revision', 'mock_test')",
            name="ck_schedule_activity_type",
        ),
        CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes > 0",
            name="ck_schedule_duration",
        ),
        CheckConstraint(
            "schedule_plan_id IS NULL OR (lesson_id IS NULL AND title IS NOT NULL)",
            name="ck_planned_schedule_has_title",
        ),
        Index(
            "ux_schedules_learning_path_day",
            "learning_path",
            "cohort",
            "scheduled_date",
            unique=True,
            sqlite_where=text("status NOT IN ('cancelled', 'draft')"),
            postgresql_where=text("status NOT IN ('cancelled', 'draft')"),
        ),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    lesson_id = db.Column(Uuid(as_uuid=False), nullable=True)
    cohort = db.Column(String(64), nullable=False)
    learning_path = db.Column(String(64), nullable=False)
    scheduled_date = db.Column(Date, nullable=False)
    start_time = db.Column(Time, nullable=True)
    end_time = db.Column(Time, nullable=True)
    session_number = db.Column(Integer, nullable=False, default=1)
    status = db.Column(String(20), nullable=False, default="scheduled")
    teacher_id = db.Column(Uuid(as_uuid=False), nullable=True)
    meeting_url = db.Column(Text, nullable=True)
    schedule_plan_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("syllabus_schedule_plans.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    syllabus_topic_id = db.Column(Uuid(as_uuid=False), nullable=True, index=True)
    subject_id = db.Column(Uuid(as_uuid=False), nullable=True, index=True)
    activity_type = db.Column(String(16), nullable=False, default="lesson")
    title = db.Column(Text, nullable=True)
    duration_minutes = db.Column(Integer, nullable=True)
    teacher_persona_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("ai_teacher_personas.id", ondelete="SET NULL"),
        nullable=True,
    )
    preparation_due_date = db.Column(Date, nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class StudentScheduleProgress(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "student_schedule_progress"
    __table_args__ = (
        UniqueConstraint("profile_id", "schedule_entry_id", name="uq_student_schedule_progress"),
        CheckConstraint("status IN ('pending', 'completed')", name="ck_student_schedule_status"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    profile_id = db.Column(ProfileId, nullable=False, index=True)
    schedule_entry_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("lesson_schedules.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = db.Column(String(16), nullable=False, default="pending")
    completed_at = db.Column(DateTime(timezone=True), nullable=True)
    reviewed_section_keys = db.Column(JSONColumn, nullable=False, default=list)
    completed_section_keys = db.Column(JSONColumn, nullable=False, default=list)
    completion_confirmed = db.Column(Boolean, nullable=False, default=False)
    bookmarked = db.Column(Boolean, nullable=False, default=False)
    bookmarked_section_keys = db.Column(JSONColumn, nullable=False, default=list)
    important_section_keys = db.Column(JSONColumn, nullable=False, default=list)
    personal_notes = db.Column(JSONColumn, nullable=False, default=dict)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


__all__ = [
    "ScheduledClass",
    "StudentScheduleProgress",
    "SyllabusSchedulePlan",
    "SyllabusTopicDependency",
]
