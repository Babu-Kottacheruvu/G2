"""Portable persistence models for fictional, subject-specific AI teachers."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    ARRAY,
    JSON,
    Boolean,
    CheckConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.extensions.database import db

JSONColumn = JSON().with_variant(JSONB(), "postgresql")
LanguageList = ARRAY(String()).with_variant(JSON(), "sqlite")


def new_uuid() -> str:
    return str(uuid.uuid4())


class AITeacherPersona(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "ai_teacher_personas"
    __table_args__ = (
        UniqueConstraint("subject_id", name="uq_ai_teacher_persona_subject"),
        CheckConstraint(
            "teaching_depth IN ('foundational', 'intermediate', 'comprehensive', 'exam-focused')",
            name="ck_ai_teacher_persona_depth",
        ),
        CheckConstraint(
            "recommended_lesson_minutes BETWEEN 20 AND 240",
            name="ck_ai_teacher_persona_lesson_duration",
        ),
    )

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    subject_id = db.Column(db.Uuid(as_uuid=False), nullable=False, index=True)
    name = db.Column(String(120), nullable=False)
    teaching_specialization = db.Column(String(255), nullable=False)
    teaching_methodology = db.Column(Text, nullable=False)
    communication_style = db.Column(String(255), nullable=False)
    language_capabilities = db.Column(LanguageList, nullable=False, default=lambda: ["en", "te"])
    teaching_depth = db.Column(String(24), nullable=False, default="comprehensive")
    recommended_lesson_minutes = db.Column(Integer, nullable=False, default=60)
    exam_preparation_expertise = db.Column(Text, nullable=False)
    is_active = db.Column(Boolean, nullable=False, default=True)
    created_by = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
        onupdate=db.func.now(),
    )


__all__ = ["AITeacherPersona", "JSONColumn", "new_uuid"]
