"""Deterministic bilingual traceability, citation, and content-quality checks."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.modules.lessons.schemas import BilingualLessonContent

_NUMBER_PATTERN = re.compile(r"(?<![\w])\d+(?:[.,:/-]\d+)*(?![\w])")


def _citation_issues(
    citation: dict[str, Any],
    allowed_references: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    reference = allowed_references.get(citation["reference_id"])
    if reference is None:
        return [
            {
                "code": "unknown_reference",
                "reference_id": citation["reference_id"],
                "message": "Citation does not refer to an approved source.",
            }
        ]
    pages = set(reference.get("pages", []))
    invalid_pages = sorted(set(citation.get("page_numbers", [])) - pages)
    if invalid_pages:
        return [
            {
                "code": "unknown_source_page",
                "reference_id": citation["reference_id"],
                "page_numbers": invalid_pages,
                "message": "Citation includes a page not present in the approved source.",
            }
        ]
    return []


def validate_lesson_quality(
    content: BilingualLessonContent,
    *,
    required_subtopic_ids: list[str],
    allowed_references: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Measure content completeness and block publication on traceability failures."""
    required = set(required_subtopic_ids)
    findings: list[dict[str, Any]] = []
    invalid_citations: list[dict[str, Any]] = []
    language_content = [content.english, content.telugu]
    section_maps = [
        {section.section_key: section for section in language.sections}
        for language in language_content
    ]

    english_keys = set(section_maps[0])
    telugu_keys = set(section_maps[1])
    if english_keys != telugu_keys:
        findings.append(
            {
                "code": "section_mismatch",
                "message": "English and Telugu lessons must include the same applicable sections.",
                "english_only": sorted(english_keys - telugu_keys),
                "telugu_only": sorted(telugu_keys - english_keys),
            }
        )
    for key in english_keys & telugu_keys:
        en_section = section_maps[0][key]
        te_section = section_maps[1][key]
        if set(en_section.covered_subtopic_ids) != set(te_section.covered_subtopic_ids):
            findings.append(
                {
                    "code": "bilingual_traceability_mismatch",
                    "section_key": key,
                    "message": (
                        "English and Telugu sections must cover the same official subtopics."
                    ),
                }
            )
        if len(te_section.content) < len(en_section.content) * 0.55:
            findings.append(
                {
                    "code": "telugu_depth_review",
                    "section_key": key,
                    "message": (
                        "Telugu explanation is substantially shorter than the English section."
                    ),
                    "english_characters": len(en_section.content),
                    "telugu_characters": len(te_section.content),
                }
            )
    if len(content.english.quiz_questions) != len(content.telugu.quiz_questions):
        findings.append(
            {
                "code": "bilingual_quiz_mismatch",
                "message": (
                    "English and Telugu versions must include the same number of quiz questions."
                ),
            }
        )

    covered: set[str] = set()
    for language in language_content:
        language_covered: set[str] = set()
        normalized_sections: set[str] = set()
        for section in language.sections:
            language_covered.update(section.covered_subtopic_ids)
            normalized = unicodedata.normalize("NFKC", section.content).casefold().strip()
            if normalized and normalized in normalized_sections:
                findings.append(
                    {
                        "code": "duplicate_section",
                        "language": language.language,
                        "section_key": section.section_key,
                        "message": "Two lesson sections repeat identical content.",
                    }
                )
            normalized_sections.add(normalized)
            if _NUMBER_PATTERN.findall(section.content) and not section.citations:
                findings.append(
                    {
                        "code": "uncited_numerical_claim",
                        "language": language.language,
                        "section_key": section.section_key,
                        "message": "Numerical claims need an approved source citation.",
                    }
                )
            if not section.citations:
                findings.append(
                    {
                        "code": "uncited_section",
                        "language": language.language,
                        "section_key": section.section_key,
                        "message": (
                            "Section has no approved source citation; verify factual claims."
                        ),
                    }
                )
            for citation in section.citations:
                invalid_citations.extend(
                    _citation_issues(citation.model_dump(), allowed_references)
                )
        for question in language.quiz_questions:
            extra_quiz_ids = set(question.covered_subtopic_ids) - required
            if extra_quiz_ids:
                findings.append(
                    {
                        "code": "unknown_subtopic",
                        "language": language.language,
                        "subtopic_ids": sorted(extra_quiz_ids),
                        "message": "Quiz traceability includes IDs outside the approved topic.",
                    }
                )
            if not question.citations:
                findings.append(
                    {
                        "code": "uncited_quiz_question",
                        "language": language.language,
                        "message": (
                            "Quiz questions and answer explanations need approved citations."
                        ),
                    }
                )
            for citation in question.citations:
                invalid_citations.extend(
                    _citation_issues(citation.model_dump(), allowed_references)
                )
        if language.language == "en":
            covered = language_covered
        missing = required - language_covered
        extra = language_covered - required
        if missing:
            findings.append(
                {
                    "code": "missing_subtopic_coverage",
                    "language": language.language,
                    "subtopic_ids": sorted(missing),
                    "message": "Every official subtopic must map to at least one lesson section.",
                }
            )
        if extra:
            findings.append(
                {
                    "code": "unknown_subtopic",
                    "language": language.language,
                    "subtopic_ids": sorted(extra),
                    "message": "Lesson traceability includes IDs outside the approved topic.",
                }
            )

    if invalid_citations:
        findings.extend(invalid_citations)
    english_numbers = sorted(
        _NUMBER_PATTERN.findall(
            " ".join(
                [content.english.title, content.english.summary]
                + [section.content for section in content.english.sections]
                + [
                    question.question + question.explanation
                    for question in content.english.quiz_questions
                ]
            )
        )
    )
    telugu_numbers = sorted(
        _NUMBER_PATTERN.findall(
            " ".join(
                [content.telugu.title, content.telugu.summary]
                + [section.content for section in content.telugu.sections]
                + [
                    question.question + question.explanation
                    for question in content.telugu.quiz_questions
                ]
            )
        )
    )
    if english_numbers != telugu_numbers:
        findings.append(
            {
                "code": "numeric_consistency",
                "message": "English and Telugu versions contain different numeric tokens.",
                "english_numbers": english_numbers,
                "telugu_numbers": telugu_numbers,
            }
        )

    blocking_codes = {
        "section_mismatch",
        "missing_subtopic_coverage",
        "unknown_subtopic",
        "unknown_reference",
        "unknown_source_page",
        "numeric_consistency",
        "uncited_section",
        "uncited_numerical_claim",
        "uncited_quiz_question",
        "duplicate_section",
        "bilingual_traceability_mismatch",
        "telugu_depth_review",
        "bilingual_quiz_mismatch",
    }
    score = max(
        0,
        100
        - 15 * sum(item["code"] in blocking_codes for item in findings)
        - 5 * sum(item["code"] not in blocking_codes for item in findings),
    )
    missing_subtopic_ids = sorted(required - covered)
    return {
        "required_subtopic_ids": sorted(required),
        "covered_subtopic_ids": sorted(covered),
        "missing_subtopic_ids": missing_subtopic_ids,
        "invalid_citations": invalid_citations,
        "findings": findings,
        "score": score,
        "publishable": not any(item["code"] in blocking_codes for item in findings),
    }


__all__ = ["validate_lesson_quality"]
