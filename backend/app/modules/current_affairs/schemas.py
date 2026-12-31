"""Validated current-affairs editorial and student assessment payloads."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CurrentAffairMcqInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(min_length=5, max_length=1000)
    question_te: str = Field(min_length=3, max_length=1000)
    options: dict[Literal["A", "B", "C", "D"], str]
    correct_option_id: Literal["A", "B", "C", "D"]
    explanation_en: str = Field(min_length=5, max_length=2000)
    explanation_te: str = Field(min_length=5, max_length=2000)

    def model_post_init(self, __context: object) -> None:
        if set(self.options) != {"A", "B", "C", "D"} or any(
            not value.strip() for value in self.options.values()
        ):
            raise ValueError("Each MCQ must contain four non-empty options A through D")


class CurrentAffairSourceInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    publication_name: str = Field(min_length=2, max_length=255)
    original_url: str = Field(min_length=8, max_length=2000, pattern=r"^https?://")
    source_published_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class CurrentAffairInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=5, max_length=255)
    title_te: str = Field(min_length=3, max_length=255)
    published_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    category: Literal[
        "andhra_pradesh",
        "national",
        "international",
        "economy",
        "science_technology",
        "environment",
        "government_schemes",
        "appointments",
        "awards",
        "sports",
    ]
    summary: str = Field(min_length=10, max_length=1000)
    summary_te: str = Field(min_length=10, max_length=1000)
    content: str = Field(min_length=20, max_length=12000)
    content_te: str = Field(min_length=20, max_length=12000)
    appsc_relevance: str = Field(min_length=10, max_length=3000)
    source_published_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    sources: list[CurrentAffairSourceInput] = Field(min_length=1, max_length=10)
    subject_id: str | None = Field(default=None, max_length=36)
    topic_id: str | None = Field(default=None, max_length=36)
    questions: list[CurrentAffairMcqInput] = Field(default_factory=list, max_length=20)

    @field_validator("subject_id", "topic_id")
    @classmethod
    def valid_syllabus_ids(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return str(UUID(value))


class GeneratedAffairContent(BaseModel):
    title: str = Field(min_length=5, max_length=255)
    title_te: str = Field(min_length=3, max_length=255)
    summary: str = Field(min_length=10, max_length=1000)
    summary_te: str = Field(min_length=10, max_length=1000)
    content: str = Field(min_length=20, max_length=8000)
    content_te: str = Field(min_length=20, max_length=8000)
    appsc_relevance: str = Field(min_length=10, max_length=3000)
    questions: list[CurrentAffairMcqInput] = Field(default_factory=list, max_length=10)


class CurrentAffairAIRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    entry_id: str = Field(min_length=36, max_length=36)
    source_material: str = Field(min_length=20, max_length=20_000)

    @field_validator("entry_id")
    @classmethod
    def valid_entry_id(cls, value: str) -> str:
        return str(UUID(value))


class WorkflowRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    comments: str | None = Field(default=None, max_length=2000)


class CurrentAffairQuizSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: dict[str, Literal["A", "B", "C", "D"]] = Field(max_length=20)
