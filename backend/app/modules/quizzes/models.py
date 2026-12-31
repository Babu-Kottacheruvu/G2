"""Persistence models for versioned questions and server-graded assessments."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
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
from app.modules.teachers.models import JSONColumn


class AssessmentDefinition(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "assessment_definitions"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('topic', 'unit', 'subject', 'cumulative', 'screening', "
            "'mains_paper_i', 'mains_paper_ii')",
            name="ck_assessment_definition_kind",
        ),
        CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_assessment_definition_status",
        ),
        CheckConstraint("question_count >= 0", name="ck_assessment_question_count"),
        CheckConstraint("duration_minutes > 0", name="ck_assessment_duration"),
        CheckConstraint("marks_per_question > 0", name="ck_assessment_marks_per_question"),
        CheckConstraint(
            "negative_marking_numerator >= 0 AND negative_marking_denominator > 0",
            name="ck_assessment_negative_marking",
        ),
        Index(
            "ix_assessment_definitions_published",
            "syllabus_version_id",
            "kind",
            "status",
            "updated_at",
        ),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind = db.Column(String(24), nullable=False)
    title = db.Column(String(255), nullable=False)
    title_te = db.Column(String(255), nullable=False)
    stage_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    paper_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    subject_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    unit_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    topic_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    question_count = db.Column(Integer, nullable=False)
    question_bands = db.Column(JSONColumn, nullable=False, default=list)
    duration_minutes = db.Column(Integer, nullable=False)
    marks_per_question = db.Column(db.Numeric(7, 3), nullable=False)
    negative_marking_numerator = db.Column(Integer, nullable=False)
    negative_marking_denominator = db.Column(Integer, nullable=False)
    difficulty_distribution = db.Column(
        JSONColumn, nullable=False, default=lambda: {"easy": 30, "medium": 50, "hard": 20}
    )
    question_types = db.Column(JSONColumn, nullable=False, default=lambda: ["single_choice"])
    max_attempts = db.Column(Integer, nullable=False, default=0)
    status = db.Column(String(16), nullable=False, default="draft", index=True)
    workflow_state = db.Column(String(24), nullable=False, default="DRAFT")
    review_note = db.Column(Text, nullable=True)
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


class AssessmentQuestionVersion(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "assessment_question_versions"
    __table_args__ = (
        UniqueConstraint("stable_id", "version_number", name="uq_assessment_question_version"),
        CheckConstraint(
            "question_type IN ('single_choice', 'match_the_following', 'statement_based', "
            "'assertion_reason', 'chronology', 'data_calculation')",
            name="ck_assessment_question_type",
        ),
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')",
            name="ck_assessment_question_difficulty",
        ),
        CheckConstraint(
            "verification_status IN ('draft', 'pending_review', 'verified', 'rejected')",
            name="ck_assessment_question_verification_status",
        ),
        Index(
            "ux_assessment_question_current",
            "stable_id",
            unique=True,
            sqlite_where=text("is_current = 1"),
            postgresql_where=text("is_current"),
        ),
        Index(
            "ix_assessment_question_pool",
            "syllabus_version_id",
            "topic_node_id",
            "verification_status",
        ),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    stable_id = db.Column(Uuid(as_uuid=False), nullable=False, index=True)
    version_number = db.Column(Integer, nullable=False)
    prior_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("assessment_question_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    stage_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    paper_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    subject_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    unit_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    topic_node_id = db.Column(
        Uuid(as_uuid=False), ForeignKey("published_syllabus_nodes.id", ondelete="RESTRICT")
    )
    question_type = db.Column(String(32), nullable=False)
    difficulty = db.Column(String(16), nullable=False)
    content = db.Column(JSONColumn, nullable=False)
    answer_key = db.Column(JSONColumn, nullable=False)
    explanations = db.Column(JSONColumn, nullable=False)
    source = db.Column(JSONColumn, nullable=False)
    is_ai_generated = db.Column(Boolean, nullable=False, default=False)
    verification_status = db.Column(String(20), nullable=False, default="draft")
    reviewer_note = db.Column(Text, nullable=True)
    created_by = db.Column(ProfileId, nullable=False)
    reviewed_by = db.Column(ProfileId, nullable=True)
    reviewed_at = db.Column(DateTime(timezone=True), nullable=True)
    is_current = db.Column(Boolean, nullable=False, default=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class AssessmentAttempt(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        UniqueConstraint("profile_id", "idempotency_key", name="uq_assessment_attempt_start_key"),
        UniqueConstraint(
            "profile_id", "submission_key", name="uq_assessment_attempt_submission_key"
        ),
        CheckConstraint(
            "status IN ('in_progress', 'submitted', 'expired')",
            name="ck_assessment_attempt_status",
        ),
        CheckConstraint("time_spent_seconds >= 0", name="ck_assessment_time_spent"),
        Index("ix_assessment_attempt_history", "profile_id", "created_at"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    assessment_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("assessment_definitions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    profile_id = db.Column(ProfileId, nullable=False, index=True)
    idempotency_key = db.Column(String(80), nullable=False)
    submission_key = db.Column(String(80), nullable=True)
    attempt_number = db.Column(Integer, nullable=False)
    syllabus_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("official_syllabus_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    definition_snapshot = db.Column(JSONColumn, nullable=False)
    started_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    expires_at = db.Column(DateTime(timezone=True), nullable=False)
    submitted_at = db.Column(DateTime(timezone=True), nullable=True)
    time_spent_seconds = db.Column(Integer, nullable=False, default=0)
    status = db.Column(String(16), nullable=False, default="in_progress")
    score = db.Column(db.Numeric(10, 4), nullable=True)
    maximum_score = db.Column(db.Numeric(10, 4), nullable=False)
    correct_count = db.Column(Integer, nullable=True)
    incorrect_count = db.Column(Integer, nullable=True)
    unanswered_count = db.Column(Integer, nullable=True)
    negative_marks = db.Column(db.Numeric(10, 4), nullable=True)
    result_snapshot = db.Column(JSONColumn, nullable=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class AssessmentAttemptItem(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "assessment_attempt_items"
    __table_args__ = (
        UniqueConstraint("attempt_id", "position", name="uq_assessment_attempt_position"),
        UniqueConstraint("attempt_id", "stable_question_id", name="uq_assessment_attempt_question"),
        Index("ix_assessment_attempt_items_attempt", "attempt_id", "position"),
    )

    id = db.Column(Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    attempt_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_version_id = db.Column(
        Uuid(as_uuid=False),
        ForeignKey("assessment_question_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    stable_question_id = db.Column(Uuid(as_uuid=False), nullable=False)
    position = db.Column(Integer, nullable=False)
    question_snapshot = db.Column(JSONColumn, nullable=False)
    selected_option_id = db.Column(String(8), nullable=True)
    is_marked_for_review = db.Column(Boolean, nullable=False, default=False)
    answered_at = db.Column(DateTime(timezone=True), nullable=True)


__all__ = [
    "AssessmentAttempt",
    "AssessmentAttemptItem",
    "AssessmentDefinition",
    "AssessmentQuestionVersion",
]
