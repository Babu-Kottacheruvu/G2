"""Strict schemas for AI-generated bilingual APPSC lesson content."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LanguageCode = Literal["en", "te"]
LessonSectionKey = Literal[
    "topic_introduction",
    "background_context",
    "detailed_explanation",
    "subtopic_explanation",
    "important_concepts",
    "dates_events",
    "personalities",
    "places_geography",
    "causes_consequences",
    "real_world_examples",
    "comparison",
    "appsc_facts",
    "confused_concepts",
    "verified_exam_connections",
    "probable_question_concepts",
    "quick_revision",
    "key_takeaways",
]


class StrictLessonModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LessonGenerationRequest(StrictLessonModel):
    syllabus_version_id: str = Field(min_length=1, max_length=64)
    topic_id: str = Field(min_length=1, max_length=64)
    teacher_persona_id: str = Field(min_length=1, max_length=64)
    language: Literal["en", "te", "both"] = "both"
    approved_reference_ids: list[str] = Field(default_factory=list, max_length=20)
    previous_lesson_context: str | None = Field(default=None, max_length=20_000)

    @field_validator("approved_reference_ids")
    @classmethod
    def reference_ids_are_unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Approved reference IDs must be unique")
        return value


class SourceCitation(StrictLessonModel):
    reference_id: str = Field(min_length=1, max_length=64)
    page_numbers: list[int] = Field(default_factory=list, max_length=100)
    note: str = Field(min_length=1, max_length=500)

    @field_validator("page_numbers")
    @classmethod
    def page_numbers_are_valid(cls, value: list[int]) -> list[int]:
        if any(page < 1 for page in value) or len(set(value)) != len(value):
            raise ValueError("Citation pages must be unique positive page numbers")
        return value


class LessonSection(StrictLessonModel):
    section_key: LessonSectionKey
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=30_000)
    covered_subtopic_ids: list[str] = Field(default_factory=list, max_length=100)
    citations: list[SourceCitation] = Field(default_factory=list, max_length=30)


class QuizOption(StrictLessonModel):
    option_id: Literal["A", "B", "C", "D"]
    text: str = Field(min_length=1, max_length=1000)


class LessonQuizQuestion(StrictLessonModel):
    question: str = Field(min_length=1, max_length=3000)
    options: list[QuizOption] = Field(min_length=4, max_length=4)
    correct_option_id: Literal["A", "B", "C", "D"]
    explanation: str = Field(min_length=1, max_length=3000)
    covered_subtopic_ids: list[str] = Field(default_factory=list, max_length=100)
    citations: list[SourceCitation] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def option_ids_are_unique(self) -> LessonQuizQuestion:
        option_ids = [option.option_id for option in self.options]
        if len(set(option_ids)) != len(option_ids):
            raise ValueError("Quiz option IDs must be unique")
        if self.correct_option_id not in option_ids:
            raise ValueError("The correct option must exist in the option list")
        return self


class LessonLanguageContent(StrictLessonModel):
    language: LanguageCode
    title: str = Field(min_length=1, max_length=255)
    summary: str = Field(min_length=1, max_length=5000)
    sections: list[LessonSection] = Field(min_length=1, max_length=40)
    quiz_questions: list[LessonQuizQuestion] = Field(min_length=3, max_length=20)

    @model_validator(mode="after")
    def section_keys_are_unique(self) -> LessonLanguageContent:
        keys = [section.section_key for section in self.sections]
        if len(set(keys)) != len(keys):
            raise ValueError("Lesson section keys must be unique within a language")
        return self


class BilingualLessonContent(StrictLessonModel):
    english: LessonLanguageContent
    telugu: LessonLanguageContent

    @model_validator(mode="after")
    def validate_language_labels(self) -> BilingualLessonContent:
        if self.english.language != "en" or self.telugu.language != "te":
            raise ValueError(
                "Lesson outputs must include English and Telugu in their matching fields"
            )
        return self


class LessonEditRequest(StrictLessonModel):
    content: BilingualLessonContent
    reviewer_note: str | None = Field(default=None, max_length=2000)


class LessonReviewRequest(StrictLessonModel):
    reviewer_note: str | None = Field(default=None, max_length=2000)


class ClassroomProgressUpdate(StrictLessonModel):
    reviewed_section_keys: list[str] = Field(max_length=40)
    completed_section_keys: list[str] = Field(max_length=40)
    bookmarked: bool = False
    bookmarked_section_keys: list[str] = Field(max_length=40)
    important_section_keys: list[str] = Field(max_length=40)
    personal_notes: dict[str, str] = Field(default_factory=dict, max_length=40)

    @model_validator(mode="after")
    def validate_progress_keys(self) -> ClassroomProgressUpdate:
        for field_name in (
            "reviewed_section_keys",
            "completed_section_keys",
            "bookmarked_section_keys",
            "important_section_keys",
        ):
            values = getattr(self, field_name)
            if len(set(values)) != len(values):
                raise ValueError(f"{field_name} must not contain duplicates")
        if not set(self.completed_section_keys).issubset(self.reviewed_section_keys):
            raise ValueError("A section must be reviewed before it can be marked complete")
        if any(len(note) > 5000 for note in self.personal_notes.values()):
            raise ValueError("Personal notes must be 5000 characters or fewer")
        return self


class ClassroomCompletionRequest(StrictLessonModel):
    confirmed: Literal[True]


class ClassroomQuizSubmission(StrictLessonModel):
    answers: dict[str, Literal["A", "B", "C", "D"]] = Field(min_length=1, max_length=20)


class ApprovedReferenceCreate(StrictLessonModel):
    title: str = Field(min_length=1, max_length=255)
    source_type: Literal["book", "government_doc", "website", "other"]
    authors: str | None = Field(default=None, max_length=255)
    url: str | None = Field(default=None, max_length=2000)
    content: str = Field(min_length=1, max_length=100_000)
    pages: dict[int, str] = Field(default_factory=dict)
    language_code: Literal["en", "te"] | None = None

    @field_validator("pages")
    @classmethod
    def source_pages_are_valid(cls, value: dict[int, str]) -> dict[int, str]:
        if any(page < 1 for page in value):
            raise ValueError("Reference pages must be positive page numbers")
        return value


class LessonClaimCheck(StrictLessonModel):
    supported_reference_ids: list[str] = Field(default_factory=list)


class LessonTraceability(StrictLessonModel):
    required_subtopic_ids: list[str] = Field(default_factory=list)
    covered_subtopic_ids: list[str] = Field(default_factory=list)
    missing_subtopic_ids: list[str] = Field(default_factory=list)
    invalid_citations: list[dict[str, Any]] = Field(default_factory=list)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    score: int = Field(ge=0, le=100)
    publishable: bool


__all__ = [
    "ApprovedReferenceCreate",
    "BilingualLessonContent",
    "ClassroomCompletionRequest",
    "ClassroomProgressUpdate",
    "ClassroomQuizSubmission",
    "LessonEditRequest",
    "LessonGenerationRequest",
    "LessonLanguageContent",
    "LessonReviewRequest",
    "LessonSection",
    "LessonTraceability",
    "SourceCitation",
]
