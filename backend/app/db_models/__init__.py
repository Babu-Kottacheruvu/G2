"""Canonical PostgreSQL/Supabase SQLAlchemy ORM models.

These models map to the SQL migrations in backend/db/migrations/ using an isolated
declarative base (CanonicalBase.metadata) so they never pollute Flask-SQLAlchemy's
db.metadata used by the SQLite local-dev fallback.
"""

from __future__ import annotations

from app.db_models.assessments import (
    MockExam,
    MockExamSection,
    Question,
    QuestionExplanation,
    QuestionOption,
    Quiz,
    QuizAttempt,
    StudentAnswer,
)
from app.db_models.base import CanonicalBase
from app.db_models.engagement import (
    AuditLog,
    Bookmark,
    ContentReview,
    CurrentAffair,
    RevisionTask,
)
from app.db_models.identity import (
    Notification,
    NotificationSyllabusVersion,
    Profile,
    Role,
)
from app.db_models.syllabus import (
    Subject,
    SyllabusPaper,
    SyllabusStage,
    SyllabusSubtopic,
    SyllabusTopic,
    SyllabusUnit,
    SyllabusVersion,
)
from app.db_models.teaching import (
    Lesson,
    LessonProgress,
    LessonReference,
    LessonSchedule,
    LessonSection,
    Teacher,
    TeacherAssignment,
)

CANONICAL_MODELS: tuple[type[object], ...] = (
    Role,
    Profile,
    Notification,
    NotificationSyllabusVersion,
    SyllabusVersion,
    SyllabusStage,
    SyllabusPaper,
    Subject,
    SyllabusUnit,
    SyllabusTopic,
    SyllabusSubtopic,
    Teacher,
    TeacherAssignment,
    Lesson,
    LessonSection,
    LessonReference,
    LessonProgress,
    LessonSchedule,
    Quiz,
    Question,
    QuestionOption,
    QuestionExplanation,
    QuizAttempt,
    StudentAnswer,
    MockExam,
    MockExamSection,
    RevisionTask,
    Bookmark,
    CurrentAffair,
    ContentReview,
    AuditLog,
)


def register_canonical_models() -> None:
    """Ensure all canonical model classes are imported and mapped on CanonicalBase."""
    for _ in CANONICAL_MODELS:
        continue


__all__ = [
    "AuditLog",
    "Bookmark",
    "CANONICAL_MODELS",
    "CanonicalBase",
    "ContentReview",
    "CurrentAffair",
    "Lesson",
    "LessonProgress",
    "LessonReference",
    "LessonSchedule",
    "LessonSection",
    "MockExam",
    "MockExamSection",
    "Notification",
    "NotificationSyllabusVersion",
    "Profile",
    "Question",
    "QuestionExplanation",
    "QuestionOption",
    "Quiz",
    "QuizAttempt",
    "RevisionTask",
    "Role",
    "StudentAnswer",
    "Subject",
    "SyllabusPaper",
    "SyllabusStage",
    "SyllabusSubtopic",
    "SyllabusTopic",
    "SyllabusUnit",
    "SyllabusVersion",
    "Teacher",
    "TeacherAssignment",
    "register_canonical_models",
]
