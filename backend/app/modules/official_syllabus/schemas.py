"""Pydantic schemas for Groq structured classification and API payload validation.

Official wording is intentionally NOT stripped or normalized in these models: preserving
verbatim notification terminology is a strict accuracy requirement.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

NodeType = Literal["stage", "paper", "subject", "unit", "topic", "subtopic"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BaseExtractedNode(StrictModel):
    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=500)
    official_wording: str = Field(min_length=1)
    source_pages: list[int] = Field(min_length=1)
    source_excerpt: str = Field(min_length=1)
    display_order: int = Field(default=0, ge=0)
    is_ambiguous: bool = False
    ambiguity_note: str | None = Field(default=None, max_length=1000)

    @field_validator("source_pages")
    @classmethod
    def check_pages(cls, value: list[int]) -> list[int]:
        if any(page < 1 for page in value):
            raise ValueError("source_pages must be 1-based positive page numbers")
        return sorted(set(value))


class SubtopicDraft(BaseExtractedNode):
    pass


class TopicDraft(BaseExtractedNode):
    subtopics: list[SubtopicDraft] = Field(default_factory=list)


class UnitDraft(BaseExtractedNode):
    topics: list[TopicDraft] = Field(default_factory=list)


class SubjectDraft(BaseExtractedNode):
    units: list[UnitDraft] = Field(default_factory=list)


class PaperDraft(BaseExtractedNode):
    marks: float | None = Field(default=None, ge=0)
    duration_minutes: int | None = Field(default=None, ge=0)
    negative_marking: str | None = Field(default=None, max_length=500)
    subjects: list[SubjectDraft] = Field(default_factory=list)


class StageDraft(BaseExtractedNode):
    papers: list[PaperDraft] = Field(default_factory=list)


class AmbiguityFlag(StrictModel):
    page_numbers: list[int] = Field(default_factory=list)
    description: str = Field(min_length=1)
    severity: Literal["info", "warning", "critical"] = "warning"


class ExtractedSyllabus(StrictModel):
    """Complete structured extraction result returned by the classifier."""

    notification_number: str | None = Field(default=None, max_length=80)
    notification_date: date | None = None
    examination_name: str | None = Field(default=None, max_length=255)
    issuing_authority: str = Field(default="APPSC", max_length=120)
    exam_year: int | None = Field(default=None, ge=1900, le=2100)
    metadata_source_pages: list[int] = Field(default_factory=list)
    stages: list[StageDraft] = Field(default_factory=list)
    ambiguity_flags: list[AmbiguityFlag] = Field(default_factory=list)

    @field_validator("metadata_source_pages")
    @classmethod
    def check_metadata_pages(cls, value: list[int]) -> list[int]:
        if any(page < 1 for page in value):
            raise ValueError("metadata_source_pages must be 1-based positive page numbers")
        return sorted(set(value))


class EditableNode(StrictModel):
    """Admin-editable node with a stable identifier."""

    id: str | None = None
    parent_id: str | None = None
    node_type: NodeType
    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=500)
    official_wording: str = Field(min_length=1)
    source_pages: list[int] = Field(default_factory=list)
    source_excerpt: str = Field(default="")
    display_order: int = Field(default=0, ge=0)
    marks: float | None = Field(default=None, ge=0)
    duration_minutes: int | None = Field(default=None, ge=0)
    negative_marking: str | None = Field(default=None, max_length=500)
    metadata: dict[str, Any] | None = None
    is_ambiguous: bool = False
    ambiguity_note: str | None = None


class PageTranscription(StrictModel):
    page_number: int = Field(ge=1)
    text: str = Field(max_length=200_000)


class SyllabusEditRequest(StrictModel):
    nodes: list[EditableNode]
    notification_number: str | None = Field(default=None, max_length=80)
    notification_date: date | None = None
    examination_name: str | None = Field(default=None, max_length=255)
    exam_year: int | None = Field(default=None, ge=1900, le=2100)
    acknowledge_warning_ids: list[str] = Field(default_factory=list)
    manual_transcriptions: list[PageTranscription] = Field(default_factory=list)

    @field_validator("manual_transcriptions")
    @classmethod
    def check_unique_transcription_pages(
        cls, value: list[PageTranscription]
    ) -> list[PageTranscription]:
        pages = [item.page_number for item in value]
        if len(pages) != len(set(pages)):
            raise ValueError("Only one manual transcription may be supplied per page")
        return value


class ApprovalRequest(StrictModel):
    verified: Literal[True]
    reviewer_note: str | None = Field(default=None, max_length=1000)


class RejectionRequest(StrictModel):
    reason: str = Field(min_length=3, max_length=1000)


def flatten_extracted(extracted: ExtractedSyllabus) -> list[dict[str, Any]]:
    """Flatten the nested classifier output into parent-linked node dictionaries."""
    nodes: list[dict[str, Any]] = []

    def add(
        node_type: NodeType,
        node: BaseExtractedNode,
        parent_code: str | None,
        **extra: Any,
    ) -> str:
        code = f"{parent_code}/{node.code}" if parent_code else node.code
        order = extra.pop("display_order", node.display_order)
        nodes.append(
            {
                "parent_code": parent_code,
                "node_type": node_type,
                "code": code,
                "title": node.title,
                "official_wording": node.official_wording,
                "source_pages": node.source_pages,
                "source_excerpt": node.source_excerpt,
                "display_order": order,
                "is_ambiguous": node.is_ambiguous,
                "ambiguity_note": node.ambiguity_note,
                **extra,
            }
        )
        return code

    for stage_order, stage in enumerate(extracted.stages):
        stage_code = add("stage", stage, None, display_order=stage.display_order or stage_order)
        for paper_order, paper in enumerate(stage.papers):
            paper_code = add(
                "paper",
                paper,
                stage_code,
                display_order=paper.display_order or paper_order,
                marks=paper.marks,
                duration_minutes=paper.duration_minutes,
                negative_marking=paper.negative_marking,
            )
            for subject_order, subject in enumerate(paper.subjects):
                subject_code = add(
                    "subject",
                    subject,
                    paper_code,
                    display_order=subject.display_order or subject_order,
                )
                for unit_order, unit in enumerate(subject.units):
                    unit_code = add(
                        "unit", unit, subject_code, display_order=unit.display_order or unit_order
                    )
                    for topic_order, topic in enumerate(unit.topics):
                        topic_code = add(
                            "topic",
                            topic,
                            unit_code,
                            display_order=topic.display_order or topic_order,
                        )
                        for subtopic_order, subtopic in enumerate(topic.subtopics):
                            add(
                                "subtopic",
                                subtopic,
                                topic_code,
                                display_order=subtopic.display_order or subtopic_order,
                            )
    return nodes
