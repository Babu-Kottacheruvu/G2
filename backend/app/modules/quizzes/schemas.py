"""Validated question-bank, assessment configuration, and attempt payloads."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

QuestionType = Literal[
    "single_choice",
    "match_the_following",
    "statement_based",
    "assertion_reason",
    "chronology",
    "data_calculation",
]
Difficulty = Literal["easy", "medium", "hard"]
OptionId = Literal["A", "B", "C", "D"]
AssessmentKind = Literal[
    "topic", "unit", "subject", "cumulative", "screening", "mains_paper_i", "mains_paper_ii"
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuestionOptionInput(StrictModel):
    option_id: OptionId
    text_en: str = Field(min_length=1, max_length=2000)
    text_te: str = Field(min_length=1, max_length=2000)


class QuestionDraft(StrictModel):
    syllabus_version_id: str = Field(min_length=1, max_length=64)
    stage_node_id: str | None = Field(default=None, max_length=64)
    paper_node_id: str | None = Field(default=None, max_length=64)
    subject_node_id: str = Field(min_length=1, max_length=64)
    unit_node_id: str = Field(min_length=1, max_length=64)
    topic_node_id: str = Field(min_length=1, max_length=64)
    question_type: QuestionType
    difficulty: Difficulty
    prompt_en: str = Field(min_length=1, max_length=6000)
    prompt_te: str = Field(min_length=1, max_length=6000)
    options: list[QuestionOptionInput] = Field(min_length=4, max_length=4)
    correct_option_id: OptionId
    explanation_en: str = Field(min_length=1, max_length=6000)
    explanation_te: str = Field(min_length=1, max_length=6000)
    option_explanations_en: dict[str, str] = Field(min_length=4, max_length=4)
    option_explanations_te: dict[str, str] = Field(min_length=4, max_length=4)
    source_title: str = Field(min_length=1, max_length=255)
    source_reference_ids: list[str] = Field(default_factory=list, max_length=10)
    source_url: str | None = Field(default=None, max_length=2000)
    source_pages: list[int] = Field(default_factory=list, max_length=100)
    source_excerpt: str = Field(min_length=1, max_length=6000)

    @model_validator(mode="after")
    def validate_option_explanations(self) -> QuestionDraft:
        option_ids = [option.option_id for option in self.options]
        if set(option_ids) != {"A", "B", "C", "D"}:
            raise ValueError("Question options must contain exactly A, B, C, and D")
        for field_name in ("option_explanations_en", "option_explanations_te"):
            explanations = getattr(self, field_name)
            if set(explanations) != {"A", "B", "C", "D"} or any(
                not text.strip() for text in explanations.values()
            ):
                raise ValueError(f"{field_name} must explain options A, B, C, and D")
        if any(page < 1 for page in self.source_pages):
            raise ValueError("Source pages must be positive")
        if len(set(self.source_pages)) != len(self.source_pages):
            raise ValueError("Source pages must not repeat")
        if len(set(self.source_reference_ids)) != len(self.source_reference_ids):
            raise ValueError("Source reference IDs must not repeat")
        return self


class QuestionGenerationRequest(StrictModel):
    syllabus_version_id: str = Field(min_length=1, max_length=64)
    stage_node_id: str | None = Field(default=None, max_length=64)
    paper_node_id: str | None = Field(default=None, max_length=64)
    subject_node_id: str = Field(min_length=1, max_length=64)
    unit_node_id: str = Field(min_length=1, max_length=64)
    topic_node_id: str = Field(min_length=1, max_length=64)
    question_type: QuestionType
    difficulty: Difficulty
    approved_reference_ids: list[str] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def reference_ids_are_unique(self) -> QuestionGenerationRequest:
        if len(set(self.approved_reference_ids)) != len(self.approved_reference_ids):
            raise ValueError("Approved reference IDs must be unique")
        return self


class QuestionGenerationOutput(StrictModel):
    prompt_en: str = Field(min_length=1, max_length=6000)
    prompt_te: str = Field(min_length=1, max_length=6000)
    options: list[QuestionOptionInput] = Field(min_length=4, max_length=4)
    correct_option_id: OptionId
    explanation_en: str = Field(min_length=1, max_length=6000)
    explanation_te: str = Field(min_length=1, max_length=6000)
    option_explanations_en: dict[str, str] = Field(min_length=4, max_length=4)
    option_explanations_te: dict[str, str] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def validate_generated_options(self) -> QuestionGenerationOutput:
        if {option.option_id for option in self.options} != {"A", "B", "C", "D"}:
            raise ValueError("Generated options must contain exactly A, B, C, and D")
        for explanations in (self.option_explanations_en, self.option_explanations_te):
            if set(explanations) != {"A", "B", "C", "D"}:
                raise ValueError("Generated output must explain all four options in both languages")
        return self


class QuestionReviewRequest(StrictModel):
    verified: bool
    reviewer_note: str | None = Field(default=None, max_length=2000)


class QuestionUpdateRequest(StrictModel):
    question: QuestionDraft
    reviewer_note: str | None = Field(default=None, max_length=2000)


class QuestionBand(StrictModel):
    minimum_topics: int = Field(ge=1)
    maximum_topics: int | None = Field(default=None, ge=1)
    question_count: int = Field(ge=1, le=200)

    @model_validator(mode="after")
    def validate_range(self) -> QuestionBand:
        if self.maximum_topics is not None and self.maximum_topics < self.minimum_topics:
            raise ValueError("Question band maximum must not be below its minimum")
        return self


class AssessmentDefinitionCreate(StrictModel):
    syllabus_version_id: str = Field(min_length=1, max_length=64)
    kind: AssessmentKind
    title: str = Field(min_length=1, max_length=255)
    title_te: str = Field(min_length=1, max_length=255)
    stage_node_id: str | None = Field(default=None, max_length=64)
    paper_node_id: str | None = Field(default=None, max_length=64)
    subject_node_id: str | None = Field(default=None, max_length=64)
    unit_node_id: str | None = Field(default=None, max_length=64)
    topic_node_id: str | None = Field(default=None, max_length=64)
    question_count: int = Field(default=0, ge=0, le=200)
    question_bands: list[QuestionBand] = Field(
        default_factory=lambda: [
            QuestionBand(minimum_topics=1, maximum_topics=5, question_count=10),
            QuestionBand(minimum_topics=6, maximum_topics=10, question_count=20),
            QuestionBand(minimum_topics=11, maximum_topics=20, question_count=30),
            QuestionBand(minimum_topics=21, maximum_topics=30, question_count=50),
            QuestionBand(minimum_topics=31, maximum_topics=None, question_count=75),
        ],
        max_length=20,
    )
    duration_minutes: int = Field(gt=0, le=600)
    marks_per_question: float = Field(gt=0, le=100)
    negative_marking_numerator: int = Field(ge=0, le=100)
    negative_marking_denominator: int = Field(gt=0, le=100)
    difficulty_distribution: dict[Difficulty, int] = Field(
        default_factory=lambda: {"easy": 30, "medium": 50, "hard": 20}
    )
    question_types: list[QuestionType] = Field(
        default_factory=lambda: ["single_choice"], min_length=1, max_length=6
    )
    max_attempts: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def validate_assessment_configuration(self) -> AssessmentDefinitionCreate:
        if self.negative_marking_numerator > self.negative_marking_denominator:
            raise ValueError("Negative marking ratio cannot exceed one mark per wrong answer")
        if sum(self.difficulty_distribution.values()) != 100:
            raise ValueError("Difficulty distribution must add up to 100 percent")
        if len(set(self.question_types)) != len(self.question_types):
            raise ValueError("Question types must not repeat")
        if self.kind == "cumulative":
            if self.question_count != 0:
                raise ValueError("Cumulative assessments use topic-count bands, not a fixed count")
            if not self.question_bands:
                raise ValueError("Cumulative assessments require configurable question bands")
        elif self.question_count < 1:
            raise ValueError("Non-cumulative assessments require a positive question count")
        return self


class AssessmentReviewRequest(StrictModel):
    approved: bool
    reviewer_note: str | None = Field(default=None, max_length=2000)


class AttemptStartRequest(StrictModel):
    idempotency_key: str = Field(min_length=8, max_length=80)


class AttemptAnswerUpdate(StrictModel):
    question_id: str = Field(min_length=1, max_length=64)
    selected_option_id: OptionId | None = None
    is_marked_for_review: bool = False


class AttemptAnswerBatch(StrictModel):
    answers: list[AttemptAnswerUpdate] = Field(max_length=200)

    @model_validator(mode="after")
    def unique_questions(self) -> AttemptAnswerBatch:
        question_ids = [answer.question_id for answer in self.answers]
        if len(set(question_ids)) != len(question_ids):
            raise ValueError("Each question may appear only once in an answer update")
        return self


class AttemptSubmitRequest(StrictModel):
    submission_key: str = Field(min_length=8, max_length=80)


__all__ = [
    "AssessmentDefinitionCreate",
    "AssessmentReviewRequest",
    "AttemptAnswerBatch",
    "AttemptStartRequest",
    "AttemptSubmitRequest",
    "QuestionDraft",
    "QuestionGenerationOutput",
    "QuestionGenerationRequest",
    "QuestionReviewRequest",
    "QuestionUpdateRequest",
]
