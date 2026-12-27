"""Mirror an approved official syllabus into the canonical curriculum tables (PostgreSQL).

The published snapshot (`published_syllabus_nodes`) remains the authoritative read model
for official wording and provenance; this mirror keeps the existing canonical tables
(`syllabus_versions` -> `subjects` -> `syllabus_units` -> `syllabus_topics`, plus stages,
papers and subtopics) synchronized so lessons, quizzes and analytics can reference the
same stable topic identifiers.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.extensions.database import db
from app.modules.official_syllabus.models import OfficialSyllabusVersion, PublishedSyllabusNode


def _short_code(prefix: str, ordinal: int) -> str:
    return f"{prefix}{ordinal}"


def _subject_group(*texts: str) -> str:
    combined = " ".join(texts).casefold()
    has_prelims = "prelims" in combined or "preliminary" in combined
    has_mains = "mains" in combined or "main examination" in combined
    if has_prelims and not has_mains:
        return "prelims"
    if has_mains and not has_prelims:
        return "mains"
    return "both"


def _clamp(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def mirror_approved_syllabus(
    version: OfficialSyllabusVersion,
    nodes: list[PublishedSyllabusNode],
    reviewer_id: str,
) -> None:
    """Populate canonical tables with the approved hierarchy using identical stable UUIDs."""
    if db.engine.dialect.name != "postgresql":
        return

    from app.db_models import (
        Subject,
        SyllabusPaper,
        SyllabusStage,
        SyllabusSubtopic,
        SyllabusTopic,
        SyllabusUnit,
        SyllabusVersion,
    )

    previous = db.session.scalar(
        select(SyllabusVersion).where(SyllabusVersion.is_current.is_(True))
    )
    if previous is not None and str(previous.id) != str(version.id):
        previous.is_current = False
        previous.status = "archived"
        if version.notification_date and not previous.effective_to:
            previous.effective_to = version.notification_date - timedelta(days=1)
        db.session.flush()

    canonical_version = SyllabusVersion(
        id=str(version.id),
        code=version.version_code,
        title=_clamp(version.title, 255),
        exam_year=version.exam_year,
        effective_from=version.notification_date,
        status="approved",
        approved_by=str(reviewer_id),
        approved_at=version.approved_at,
        published_at=version.published_at,
        is_current=True,
        official_notification_id=str(version.notification_id),
        notification_number=version.notification_number,
        notification_date=version.notification_date,
        examination_name=version.examination_name,
        negative_marking_rules=list(version.negative_marking_rules or []),
        created_by=str(reviewer_id),
        notes="Published from verified official APPSC notification",
    )
    db.session.add(canonical_version)
    db.session.flush()

    children: dict[str | None, list[PublishedSyllabusNode]] = {}
    for node in nodes:
        children.setdefault(str(node.parent_id) if node.parent_id else None, []).append(node)
    for siblings in children.values():
        siblings.sort(key=lambda n: (n.display_order, str(n.code)))

    paper_meta: dict[str, PublishedSyllabusNode] = {}
    unit_meta: dict[str, tuple[str, str]] = {}
    topic_meta: dict[str, tuple[str, str]] = {}

    for stage_no, stage in enumerate(children.get(None, []), start=1):
        db.session.add(
            SyllabusStage(
                id=str(stage.id),
                syllabus_version_id=str(version.id),
                code=_short_code("ST", stage_no),
                name=_clamp(stage.title, 255),
                source_pages=list(stage.source_pages or []),
                display_order=stage.display_order,
            )
        )
    db.session.flush()

    for paper_no, node in enumerate((n for n in nodes if n.node_type == "paper"), start=1):
        paper_meta[str(node.id)] = node
        db.session.add(
            SyllabusPaper(
                id=str(node.id),
                stage_id=str(node.parent_id),
                syllabus_version_id=str(version.id),
                code=_short_code("P", paper_no),
                name=_clamp(node.title, 255),
                marks=node.marks,
                duration_minutes=node.duration_minutes,
                negative_marking=node.negative_marking,
                source_pages=list(node.source_pages or []),
                display_order=node.display_order,
            )
        )
    db.session.flush()

    for subject_no, node in enumerate((n for n in nodes if n.node_type == "subject"), start=1):
        paper = paper_meta.get(str(node.parent_id))
        db.session.add(
            Subject(
                id=str(node.id),
                syllabus_version_id=str(version.id),
                code=_short_code("S", subject_no),
                name=_clamp(node.title, 255),
                description=node.official_wording,
                paper_code=paper.code if paper is not None else None,
                subject_group=_subject_group(
                    node.title,
                    paper.title if paper is not None else "",
                ),
                stage_id=str(paper.parent_id) if paper is not None else None,
                paper_id=str(paper.id) if paper is not None else None,
                source_pages=list(node.source_pages or []),
                official_wording=node.official_wording,
                display_order=node.display_order,
            )
        )
    db.session.flush()

    unit_counters: dict[str, int] = {}
    for node in (n for n in nodes if n.node_type == "unit"):
        subject_id = str(node.parent_id)
        ordinal = unit_counters.get(subject_id, 0) + 1
        unit_counters[subject_id] = ordinal
        code = _short_code("U", ordinal)
        unit_meta[str(node.id)] = (code, subject_id)
        db.session.add(
            SyllabusUnit(
                id=str(node.id),
                subject_id=subject_id,
                syllabus_version_id=str(version.id),
                unit_number=ordinal,
                code=code,
                title=_clamp(node.title, 255),
                description=node.official_wording,
                source_pages=list(node.source_pages or []),
                official_wording=node.official_wording,
                display_order=node.display_order,
            )
        )
    db.session.flush()

    topic_counters: dict[str, int] = {}
    for node in (n for n in nodes if n.node_type == "topic"):
        unit_id = str(node.parent_id)
        ordinal = topic_counters.get(unit_id, 0) + 1
        topic_counters[unit_id] = ordinal
        code = _short_code("T", ordinal)
        subject_id = unit_meta.get(unit_id, ("", ""))[1]
        if not subject_id:
            raise ValueError(f"Topic {node.code} has no canonical subject parent")
        topic_meta[str(node.id)] = (code, subject_id)
        db.session.add(
            SyllabusTopic(
                id=str(node.id),
                unit_id=unit_id,
                subject_id=subject_id,
                syllabus_version_id=str(version.id),
                topic_number=ordinal,
                code=code,
                title=_clamp(node.title, 255),
                description=node.official_wording,
                source_pages=list(node.source_pages or []),
                official_wording=node.official_wording,
                is_ambiguous=bool(node.is_ambiguous),
                ambiguity_note=node.ambiguity_note,
            )
        )
    db.session.flush()

    subtopic_counters: dict[str, int] = {}
    for node in (n for n in nodes if n.node_type == "subtopic"):
        topic_id = str(node.parent_id)
        ordinal = subtopic_counters.get(topic_id, 0) + 1
        subtopic_counters[topic_id] = ordinal
        code = _short_code("SB", ordinal)
        topic_info = topic_meta.get(topic_id)
        if topic_info is None:
            raise ValueError(f"Subtopic {node.code} has no canonical topic parent")
        _, subject_id = topic_info
        db.session.add(
            SyllabusSubtopic(
                id=str(node.id),
                topic_id=topic_id,
                subject_id=subject_id,
                syllabus_version_id=str(version.id),
                subtopic_number=ordinal,
                code=code,
                title=_clamp(node.title, 255),
                official_wording=node.official_wording,
                source_pages=list(node.source_pages or []),
                source_excerpt=node.source_excerpt,
                is_ambiguous=bool(node.is_ambiguous),
                ambiguity_note=node.ambiguity_note,
            )
        )
    db.session.flush()
