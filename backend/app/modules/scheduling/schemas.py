"""Validated request schemas for fictional teacher personas and schedules."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TeachingDepth = Literal["foundational", "intermediate", "comprehensive", "exam-focused"]
Complexity = Literal["easy", "medium", "hard"]


def _default_languages() -> list[Literal["en", "te"]]:
    return ["en", "te"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TeacherPersonaCreate(StrictModel):
    subject_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    teaching_specialization: str = Field(min_length=2, max_length=255)
    teaching_methodology: str = Field(min_length=10, max_length=4000)
    communication_style: str = Field(min_length=2, max_length=255)
    language_capabilities: list[Literal["en", "te"]] = Field(default_factory=_default_languages)
    teaching_depth: TeachingDepth = "comprehensive"
    recommended_lesson_minutes: int = Field(default=60, ge=20, le=240)
    exam_preparation_expertise: str = Field(min_length=2, max_length=2000)

    @field_validator("language_capabilities")
    @classmethod
    def require_bilingual_capability(
        cls, value: list[Literal["en", "te"]]
    ) -> list[Literal["en", "te"]]:
        if set(value) != {"en", "te"}:
            raise ValueError("Every APPSC AI teacher must support both English and Telugu")
        return value


class TeacherPersonaUpdate(StrictModel):
    subject_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    teaching_specialization: str = Field(min_length=2, max_length=255)
    teaching_methodology: str = Field(min_length=10, max_length=4000)
    communication_style: str = Field(min_length=2, max_length=255)
    language_capabilities: list[Literal["en", "te"]] = Field(default_factory=_default_languages)
    teaching_depth: TeachingDepth = "comprehensive"
    recommended_lesson_minutes: int = Field(default=60, ge=20, le=240)
    exam_preparation_expertise: str = Field(min_length=2, max_length=2000)
    is_active: bool = True

    @field_validator("language_capabilities")
    @classmethod
    def require_bilingual_capability(
        cls, value: list[Literal["en", "te"]]
    ) -> list[Literal["en", "te"]]:
        if set(value) != {"en", "te"}:
            raise ValueError("Every APPSC AI teacher must support both English and Telugu")
        return value


class TopicOverride(StrictModel):
    topic_id: str = Field(min_length=1, max_length=64)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    complexity: Complexity | None = None
    importance: float | None = Field(default=None, ge=0, le=100)


class ScheduleConfig(StrictModel):
    syllabus_version_id: str | None = Field(default=None, max_length=64)
    exam_date: date
    learning_start_date: date
    learning_path: str = Field(default="group2", min_length=1, max_length=64)
    cohort: str = Field(default="default", min_length=1, max_length=64)
    subject_priorities: dict[str, float] = Field(default_factory=dict)
    topic_overrides: list[TopicOverride] = Field(default_factory=list)
    replaces_schedule_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def check_dates(self) -> ScheduleConfig:
        if self.learning_start_date >= self.exam_date:
            raise ValueError("Learning must start before the examination date")
        if any(not 0.25 <= priority <= 5 for priority in self.subject_priorities.values()):
            raise ValueError("Subject priorities must be between 0.25 and 5")
        topic_ids = [item.topic_id for item in self.topic_overrides]
        if len(topic_ids) != len(set(topic_ids)):
            raise ValueError("Topic overrides must have unique topic identifiers")
        return self


class TopicDependenciesUpdate(StrictModel):
    depends_on_topic_ids: list[str] = Field(max_length=100)

    @field_validator("depends_on_topic_ids")
    @classmethod
    def unique_dependencies(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Dependencies must have unique topic identifiers")
        return value


class ScheduleCompletionUpdate(StrictModel):
    completed: bool


__all__ = [
    "ScheduleCompletionUpdate",
    "ScheduleConfig",
    "TeacherPersonaCreate",
    "TeacherPersonaUpdate",
    "TopicDependenciesUpdate",
]
