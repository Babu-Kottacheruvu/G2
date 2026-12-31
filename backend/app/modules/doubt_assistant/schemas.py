"""Validated student doubt-assistant requests and structured answer contract."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DoubtAskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(min_length=3, max_length=2000)
    language: Literal["en", "te"] = "en"
    conversation_id: str | None = Field(default=None, max_length=36)
    subject_id: str | None = Field(default=None, max_length=36)
    topic_id: str | None = Field(default=None, max_length=36)

    @field_validator("conversation_id", "subject_id", "topic_id")
    @classmethod
    def valid_uuid_or_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return str(UUID(value))


class GroundedAnswer(BaseModel):
    subject_id: str | None = None
    subject_name: str | None = None
    topic_id: str | None = None
    topic_name: str | None = None
    answer_en: str
    answer_te: str
    example_en: str = ""
    example_te: str = ""
    related_topics: list[str] = Field(default_factory=list, max_length=5)
