"""Persistence models for current-affairs workflow and student bookmarks."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)

from app.extensions.database import db
from app.modules.official_syllabus.models import ProfileId, new_uuid
from app.modules.teachers.models import JSONColumn


class CurrentAffairEntry(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "current_affairs"
    __table_args__ = (
        CheckConstraint(
            "workflow_state IN ('DRAFT', 'AI_GENERATED', 'UNDER_REVIEW', "
            "'VERIFIED', 'PUBLISHED', 'ARCHIVED')",
            name="ck_current_affair_workflow_state",
        ),
        Index("ix_current_affairs_feed", "published_on", "category", "workflow_state"),
    )

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    title = db.Column(String(255), nullable=False)
    title_te = db.Column(String(255))
    summary = db.Column(Text, nullable=False, default="")
    summary_te = db.Column(Text)
    content = db.Column(Text)
    content_te = db.Column(Text)
    category = db.Column(String(32), nullable=False)
    relevant_exam = db.Column(String(16), nullable=False, default="both")
    language = db.Column(String(4), nullable=False, default="both")
    source_name = db.Column(String(255))
    source_url = db.Column(Text)
    published_on = db.Column(Date, nullable=False)
    source_published_on = db.Column(Date)
    appsc_relevance = db.Column(Text, nullable=False, default="")
    subject_id = db.Column(db.Uuid(as_uuid=False))
    topic_id = db.Column(db.Uuid(as_uuid=False))
    workflow_state = db.Column(String(24), nullable=False, default="DRAFT")
    status = db.Column(String(20), nullable=False, default="draft")
    created_by = db.Column(ProfileId)
    reviewed_by = db.Column(ProfileId)
    verified_by = db.Column(ProfileId)
    published_by = db.Column(ProfileId)
    approved_by = db.Column(ProfileId)
    approved_at = db.Column(DateTime(timezone=True))
    verified_at = db.Column(DateTime(timezone=True))
    published_at = db.Column(DateTime(timezone=True))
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


class CurrentAffairSource(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "current_affair_sources"
    __table_args__ = (Index("ix_current_affair_sources_entry", "current_affair_id"),)

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    current_affair_id = db.Column(
        db.Uuid(as_uuid=False),
        ForeignKey("current_affairs.id", ondelete="CASCADE"),
        nullable=False,
    )
    publication_name = db.Column(String(255), nullable=False)
    original_url = db.Column(Text, nullable=False)
    source_published_on = db.Column(Date, nullable=False)
    source_excerpt = db.Column(Text)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    verified_by = db.Column(ProfileId)
    verified_at = db.Column(DateTime(timezone=True))


class CurrentAffairQuestion(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "current_affair_mcqs"
    __table_args__ = (
        CheckConstraint("correct_option_id IN ('A', 'B', 'C', 'D')", name="ck_affair_mcq_answer"),
        Index("ix_current_affair_mcqs_entry", "current_affair_id"),
    )

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    current_affair_id = db.Column(
        db.Uuid(as_uuid=False),
        ForeignKey("current_affairs.id", ondelete="CASCADE"),
        nullable=False,
    )
    question = db.Column(Text, nullable=False)
    question_te = db.Column(Text)
    options = db.Column(JSONColumn, nullable=False)
    correct_option_id = db.Column(String(1), nullable=False)
    explanation_en = db.Column(Text, nullable=False)
    explanation_te = db.Column(Text, nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)


class CurrentAffairVersion(db.Model):  # type: ignore[name-defined, misc]
    __tablename__ = "current_affair_versions"
    __table_args__ = (UniqueConstraint("current_affair_id", "version_number"),)

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    current_affair_id = db.Column(
        db.Uuid(as_uuid=False),
        ForeignKey("current_affairs.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number = db.Column(db.Integer, nullable=False)
    snapshot = db.Column(JSONColumn, nullable=False)
    workflow_state = db.Column(String(24), nullable=False)
    actor_id = db.Column(ProfileId, nullable=False)
    action = db.Column(String(32), nullable=False)
    comments = db.Column(Text)
    created_at = db.Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class CurrentAffairBookmark(db.Model):  # type: ignore[name-defined, misc]
    """Maps the existing shared bookmarks table for the SQLite app and API."""

    __tablename__ = "bookmarks"
    __table_args__ = (UniqueConstraint("profile_id", "entity_type", "entity_id"),)

    id = db.Column(db.Uuid(as_uuid=False), primary_key=True, default=new_uuid)
    profile_id = db.Column(ProfileId, nullable=False)
    entity_type = db.Column(String(24), nullable=False)
    entity_id = db.Column(db.Uuid(as_uuid=False), nullable=False)
    note = db.Column(Text)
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
    "CurrentAffairBookmark",
    "CurrentAffairEntry",
    "CurrentAffairQuestion",
    "CurrentAffairSource",
    "CurrentAffairVersion",
]
