"""Chat history and approved-content retrieval chunk models."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text

from app.extensions.database import db
from app.modules.official_syllabus.models import ProfileId, new_uuid
from app.modules.teachers.models import JSONColumn


class KnowledgeChunk(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        Index("ix_knowledge_chunks_subject_topic", "subject_id", "topic_id"),
        Index("ix_knowledge_chunks_source", "source_type", "source_id"),
    )

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    source_type = db.Column(String(24), nullable=False)
    source_id = db.Column(db.Uuid(as_uuid=False), nullable=False)
    lesson_id = db.Column(db.Uuid(as_uuid=False))
    reference_id = db.Column(db.Uuid(as_uuid=False))
    subject_id = db.Column(db.Uuid(as_uuid=False))
    topic_id = db.Column(db.Uuid(as_uuid=False))
    source_title = db.Column(String(255), nullable=False)
    section_key = db.Column(String(160), nullable=False)
    content = db.Column(Text, nullable=False)
    page_numbers = db.Column(JSONColumn, nullable=False, default=list)
    embedding_json = db.Column(JSONColumn, nullable=False)
    content_hash = db.Column(String(64), nullable=False, unique=True)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class DoubtConversation(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "doubt_conversations"
    __table_args__ = (Index("ix_doubt_conversation_owner", "profile_id", "updated_at"),)

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    profile_id = db.Column(ProfileId, nullable=False, index=True)
    title = db.Column(String(180), nullable=False)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = db.Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    deleted_at = db.Column(DateTime(timezone=True))


class DoubtMessage(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "doubt_messages"
    __table_args__ = (Index("ix_doubt_messages_conversation", "conversation_id", "created_at"),)

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    conversation_id = db.Column(
        db.Uuid(as_uuid=False),
        ForeignKey("doubt_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role = db.Column(String(12), nullable=False)
    content = db.Column(Text, nullable=False)
    language = db.Column(String(2), nullable=False)
    subject_id = db.Column(db.Uuid(as_uuid=False))
    subject_name = db.Column(String(255))
    topic_id = db.Column(db.Uuid(as_uuid=False))
    topic_name = db.Column(String(255))
    example = db.Column(Text)
    related_topics = db.Column(JSONColumn, nullable=False, default=list)
    sources = db.Column(JSONColumn, nullable=False, default=list)
    confidence = db.Column(db.Float)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


__all__ = ["DoubtConversation", "DoubtMessage", "KnowledgeChunk"]
