"""Quizzes, protected answer keys, attempts/answers and mock exams ORM models."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db_models.base import CanonicalBase, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Quiz(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "quizzes"

    subject_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False
    )
    topic_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("syllabus_topics.id", ondelete="SET NULL"), nullable=True
    )
    lesson_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True
    )
    teacher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(4), nullable=False, default="both")
    quiz_type: Mapped[str] = mapped_column(String(24), nullable=False, default="practice")
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    time_limit_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passing_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    approved_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )


class Question(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("quiz_id", "question_number"),)

    quiz_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False
    )
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_type: Mapped[str] = mapped_column(String(24), nullable=False, default="single_choice")
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    marks: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=1)
    negative_marks: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    language_code: Mapped[str] = mapped_column(String(2), nullable=False, default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class QuestionOption(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    """is_correct is protected from client SELECT by column grants (migration 008)."""

    __tablename__ = "question_options"
    __table_args__ = (UniqueConstraint("question_id", "option_number"),)

    question_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    option_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(8), nullable=False)
    option_text: Mapped[str] = mapped_column(Text, nullable=False)
    option_text_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class QuestionExplanation(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    """answer_key is protected from client SELECT by column grants (migration 008)."""

    __tablename__ = "question_explanations"

    question_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("questions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    answer_key: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_text_te: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_url: Mapped[str | None] = mapped_column(Text, nullable=True)


class QuizAttempt(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    """Score/grading columns are server-controlled and not writable by authenticated clients."""

    __tablename__ = "quiz_attempts"
    __table_args__ = (UniqueConstraint("quiz_id", "profile_id", "attempt_number"),)

    quiz_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    time_spent_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    max_score: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    percentage: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_progress")
    grading_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class StudentAnswer(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    """is_correct and marks_awarded are never INSERT/UPDATEable by authenticated clients."""

    __tablename__ = "student_answers"
    __table_args__ = (UniqueConstraint("quiz_attempt_id", "question_id"),)

    quiz_attempt_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("quiz_attempts.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    selected_option_ids: Mapped[list[str]] = mapped_column(
        ARRAY(UUID(as_uuid=False)), nullable=False, default=list
    )
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    marks_awarded: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class MockExam(UUIDPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "mock_exams"

    syllabus_version_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("syllabus_versions.id", ondelete="RESTRICT"), nullable=False
    )
    subject_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    title_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    exam_type: Mapped[str] = mapped_column(String(20), nullable=False, default="prelims")
    language: Mapped[str] = mapped_column(String(4), nullable=False, default="both")
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    total_marks: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False)
    negative_marking_ratio: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False, default=0)
    scheduled_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("profiles.id"), nullable=True
    )


class MockExamSection(UUIDPrimaryKeyMixin, TimestampMixin, CanonicalBase):
    __tablename__ = "mock_exam_sections"
    __table_args__ = (UniqueConstraint("mock_exam_id", "section_number"),)

    mock_exam_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("mock_exams.id", ondelete="CASCADE"), nullable=False
    )
    section_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_te: Mapped[str | None] = mapped_column(String(255), nullable=True)
    question_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    marks_per_question: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    negative_marks: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)


__all__ = [
    "MockExam",
    "MockExamSection",
    "Question",
    "QuestionExplanation",
    "QuestionOption",
    "Quiz",
    "QuizAttempt",
    "StudentAnswer",
]
