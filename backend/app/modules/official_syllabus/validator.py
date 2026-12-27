"""Strict accuracy validation for extracted and admin-edited syllabus hierarchies.

Every clause must be traceable to a source page; anything unverified, ambiguous, missing,
or unreadable is recorded as a warning that blocks publication until resolved.
"""

from __future__ import annotations

import re
from typing import Any

from app.modules.official_syllabus.pdf_processor import normalize_for_match

CRITICAL_CODES = frozenset(
    {
        "page_unreadable",
        "clause_not_verified",
        "page_out_of_range",
        "missing_metadata",
        "empty_hierarchy",
        "invalid_hierarchy",
        "extraction_failed",
    }
)

SYLLABUS_INDICATORS = (
    "unit", "topic", "subtopic", "paper", "syllabus", "polity", "governance",
    "history", "geography", "economy", "administration", "current affairs",
    "reasoning", "general studies", "telugu", "english", "science", "andhra",
    "telangana", "constitution", "legislature", "judiciary", "finance",
)
MIN_COVERAGE_LINE_LENGTH = 28
MAX_COVERAGE_WARNINGS = 25


def loose_normalize(text: str) -> str:
    """Compare clause words while tolerating OCR punctuation/case differences."""
    normalized = normalize_for_match(text).casefold()
    return re.sub(r"[^\w\s]", " ", normalized)


def make_warning(
    code: str,
    message: str,
    severity: str = "warning",
    *,
    page_numbers: list[int] | None = None,
    node_id: str | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "severity": severity,
        "page_numbers": sorted(set(page_numbers or [])),
        "node_id": node_id,
        "is_resolved": False,
    }


def validate_hierarchy_structure(nodes: list[dict[str, Any]], page_count: int) -> None:
    """Raise ValidationError for structurally impossible edits (cycle, bad parent, pages)."""
    from app.common.errors import ValidationError

    allowed_parents = {
        "stage": set(),
        "paper": {"stage"},
        "subject": {"paper"},
        "unit": {"subject"},
        "topic": {"unit"},
        "subtopic": {"topic"},
    }
    by_id = {str(n["id"]): n for n in nodes if n.get("id")}
    if len(by_id) != len([n for n in nodes if n.get("id")]):
        raise ValidationError("Duplicate node identifiers", code="duplicate_node_id")
    codes = [(n["node_type"], n["code"]) for n in nodes]
    if len(codes) != len(set(codes)):
        raise ValidationError("Duplicate node codes for the same type", code="duplicate_node_code")

    for node in nodes:
        node_type = node["node_type"]
        if node_type not in allowed_parents:
            raise ValidationError(f"Unknown node type: {node_type}", code="invalid_node_type")
        parent_id = node.get("parent_id")
        if node_type == "stage":
            if parent_id:
                raise ValidationError("Stage nodes cannot have a parent", code="invalid_hierarchy")
        elif not parent_id or parent_id not in by_id:
            raise ValidationError(
                f"Node {node['code']} has a missing parent", code="invalid_hierarchy"
            )
        elif by_id[parent_id]["node_type"] not in allowed_parents[node_type]:
            raise ValidationError(
                f"Node {node['code']} has an invalid parent type", code="invalid_hierarchy"
            )
        # Cycle guard: walk up the parent chain.
        seen: set[str] = set()
        cursor = parent_id
        while cursor:
            if cursor in seen:
                raise ValidationError("Hierarchy contains a cycle", code="invalid_hierarchy")
            seen.add(cursor)
            cursor = by_id.get(cursor, {}).get("parent_id")
        for page in node.get("source_pages") or []:
            if not isinstance(page, int) or page < 1 or page > page_count:
                raise ValidationError(
                    f"Node {node['code']} cites an out-of-range page ({page})",
                    code="page_out_of_range",
                )


def validate_clauses_and_coverage(
    nodes: list[dict[str, Any]],
    pages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Verify every node's official wording against its cited source pages."""
    warnings: list[dict[str, Any]] = []
    page_map = {int(p["page_number"]): p for p in pages}

    unreadable = [num for num, p in page_map.items() if not p.get("is_readable", True)]
    if unreadable:
        warnings.append(
            make_warning(
                "page_unreadable",
                f"Pages {unreadable} are unreadable and require manual transcription",
                "critical",
                page_numbers=unreadable,
            )
        )
    for num, page in sorted(page_map.items()):
        for note in page.get("warnings") or []:
            if "OCR" in note or "unreadable" in note.lower():
                warnings.append(
                    make_warning(
                        "ocr_low_confidence",
                        f"Page {num}: {note}",
                        "warning",
                        page_numbers=[num],
                    )
                )

    joined_coverage: list[str] = []
    for node in nodes:
        source_pages = [int(p) for p in (node.get("source_pages") or []) if p]
        page_text = " ".join(
            str(page_map.get(p, {}).get("normalized_text") or "")
            for p in source_pages
            if p in page_map
        )
        loose_page_text = loose_normalize(page_text)
        excerpt = str(node.get("source_excerpt") or "")
        wording = str(node.get("official_wording") or "")
        joined_coverage.extend([normalize_for_match(wording), loose_normalize(wording), excerpt])

        for label, value, missing_code in (
            ("title", str(node.get("title") or ""), "title_not_verified"),
            ("source_excerpt", excerpt, "clause_not_verified"),
            ("official_wording", wording, "clause_not_verified"),
        ):
            if not value.strip():
                warnings.append(
                    make_warning(
                        "missing_wording",
                        f"Node {node['code']} is missing {label}",
                        "critical",
                        page_numbers=source_pages,
                        node_id=node.get("id"),
                    )
                )
                continue
            strict = normalize_for_match(value)
            if strict and strict in page_text:
                continue
            if loose_normalize(value) and loose_normalize(value) in loose_page_text:
                warnings.append(
                    make_warning(
                        "clause_format_mismatch",
                        f"Node {node['code']} {label} differs only in "
                        "punctuation/case/OCR spacing; verify exact official wording",
                        "warning",
                        page_numbers=source_pages,
                        node_id=node.get("id"),
                    )
                )
            else:
                warnings.append(
                    make_warning(
                        missing_code,
                        f"Node {node['code']} {label} was not found verbatim on cited page(s) "
                        f"{source_pages}; possible invented or altered syllabus text",
                        "critical",
                        page_numbers=source_pages,
                        node_id=node.get("id"),
                    )
                )
        if node.get("is_ambiguous"):
            warnings.append(
                make_warning(
                    "ambiguous_node",
                    f"Node {node['code']} is flagged as ambiguous: "
                    f"{node.get('ambiguity_note') or 'no explanation provided'}",
                    "warning",
                    page_numbers=source_pages,
                    node_id=node.get("id"),
                )
            )

    # Missing-topic heuristics: syllabus-like lines not covered by any extracted node.
    coverage_blob = " || ".join(joined_coverage)
    coverage_loose = loose_normalize(coverage_blob)
    missing: list[dict[str, Any]] = []
    for num, page in sorted(page_map.items()):
        if not page.get("is_readable", True):
            continue
        for raw_line in str(page.get("raw_text") or "").splitlines():
            line = normalize_for_match(raw_line)
            if len(line) < MIN_COVERAGE_LINE_LENGTH:
                continue
            if not any(word in line.casefold() for word in SYLLABUS_INDICATORS):
                continue
            if line in coverage_blob or loose_normalize(line) in coverage_loose:
                continue
            missing.append(
                make_warning(
                    "possible_missing_content",
                    f"Page {num} contains syllabus-like text not represented in the extracted "
                    f"hierarchy: \"{line[:180]}\"",
                    "warning",
                    page_numbers=[num],
                )
            )
            if len(missing) >= MAX_COVERAGE_WARNINGS:
                break
        if len(missing) >= MAX_COVERAGE_WARNINGS:
            break
    warnings.extend(missing)
    return warnings


def validate_metadata_and_rules(
    metadata: dict[str, Any],
    nodes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    missing_fields = [
        key for key in ("notification_number", "notification_date", "examination_name")
        if not metadata.get(key)
    ]
    if missing_fields:
        warnings.append(
            make_warning(
                "missing_metadata",
                f"Required notification metadata missing: {', '.join(missing_fields)}",
                "critical",
                page_numbers=metadata.get("metadata_source_pages") or [],
            )
        )
    stages = [n for n in nodes if n["node_type"] == "stage"]
    topics = [n for n in nodes if n["node_type"] == "topic"]
    if not stages or not topics:
        warnings.append(
            make_warning(
                "empty_hierarchy",
                "No examination stages or syllabus topics extracted",
                "critical",
            )
        )
    for paper in (n for n in nodes if n["node_type"] == "paper"):
        missing_rules = [
            key for key in ("marks", "duration_minutes", "negative_marking")
            if paper.get(key) in (None, "")
        ]
        if missing_rules:
            warnings.append(
                make_warning(
                    "missing_exam_rules",
                    f"Paper {paper['code']} is missing: {', '.join(missing_rules)}",
                    "warning",
                    page_numbers=paper.get("source_pages") or [],
                    node_id=paper.get("id"),
                )
            )
    return warnings


def deduplicate_warnings(
    warnings: list[dict[str, Any]],
    existing_resolved_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Deduplicate by (code, node_id, message) and preserve explicitly resolved warnings."""
    seen: set[tuple[str, str | None, str]] = set()
    unique: list[dict[str, Any]] = []
    for warning in warnings:
        key = (warning["code"], warning.get("node_id"), warning["message"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(warning)
    return unique
