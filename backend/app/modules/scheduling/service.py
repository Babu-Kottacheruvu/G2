"""Teacher persona and syllabus schedule application services."""

from __future__ import annotations

from datetime import UTC, date, datetime
from math import isfinite
from typing import Any

from sqlalchemy import delete as sqlalchemy_delete
from sqlalchemy import select

from app.common.errors import ConflictError, NotFoundError, ValidationError
from app.extensions.database import db
from app.modules.official_syllabus.models import (
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    new_uuid,
)
from app.modules.scheduling.algorithm import SchedulingResult, TopicCandidate, plan_schedule
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
    SyllabusTopicDependency,
)
from app.modules.scheduling.schemas import (
    ScheduleConfig,
    TeacherPersonaCreate,
    TeacherPersonaUpdate,
)
from app.modules.teachers.guidance import build_teacher_instructions
from app.modules.teachers.models import AITeacherPersona


def _serialize_persona(persona: AITeacherPersona) -> dict[str, Any]:
    return {
        "id": str(persona.id),
        "subject_id": str(persona.subject_id),
        "name": persona.name,
        "teaching_specialization": persona.teaching_specialization,
        "teaching_methodology": persona.teaching_methodology,
        "communication_style": persona.communication_style,
        "language_capabilities": list(persona.language_capabilities or []),
        "teaching_depth": persona.teaching_depth,
        "recommended_lesson_minutes": persona.recommended_lesson_minutes,
        "exam_preparation_expertise": persona.exam_preparation_expertise,
        "is_active": persona.is_active,
    }


def _serialize_plan(plan: SyllabusSchedulePlan) -> dict[str, Any]:
    entries = list(
        db.session.scalars(
            select(ScheduledClass)
            .where(ScheduledClass.schedule_plan_id == plan.id)
            .order_by(ScheduledClass.scheduled_date, ScheduledClass.id)
        )
    )
    subject_names = _subject_names(entries)
    persona_names = _persona_names(entries)
    return {
        "id": str(plan.id),
        "syllabus_version_id": str(plan.syllabus_version_id),
        "exam_date": plan.exam_date.isoformat(),
        "learning_start_date": plan.learning_start_date.isoformat(),
        "learning_path": plan.learning_path,
        "cohort": plan.cohort,
        "subject_priorities": plan.subject_priorities or {},
        "topic_overrides": plan.topic_overrides or [],
        "conflicts": plan.conflicts or [],
        "status": plan.status,
        "is_current": plan.is_current,
        "revision_of_id": str(plan.revision_of_id) if plan.revision_of_id else None,
        "entries": [
            _serialize_class(
                item,
                subject_name=subject_names.get(item.subject_id),
                teacher_persona_name=persona_names.get(item.teacher_persona_id),
            )
            for item in entries
        ],
    }


def _serialize_class(
    item: ScheduledClass,
    progress: StudentScheduleProgress | None = None,
    *,
    subject_name: str | None = None,
    teacher_persona_name: str | None = None,
) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "schedule_plan_id": str(item.schedule_plan_id) if item.schedule_plan_id else None,
        "activity_type": item.activity_type,
        "title": item.title,
        "topic_id": str(item.syllabus_topic_id) if item.syllabus_topic_id else None,
        "subject_id": str(item.subject_id) if item.subject_id else None,
        "subject_name": subject_name,
        "scheduled_date": item.scheduled_date.isoformat(),
        "duration_minutes": item.duration_minutes,
        "teacher_persona_id": str(item.teacher_persona_id) if item.teacher_persona_id else None,
        "teacher_persona_name": teacher_persona_name,
        "preparation_due_date": (
            item.preparation_due_date.isoformat() if item.preparation_due_date else None
        ),
        "status": (
            progress.status
            if progress is not None
            else "pending"
            if item.activity_type == "topic" and item.status != "draft"
            else item.status
        ),
        "completed_at": progress.completed_at.isoformat()
        if progress and progress.completed_at
        else None,
    }


class SchedulingService:
    """Coordinates all schedule reads and draft/publication transitions."""

    def list_personas(self) -> list[dict[str, Any]]:
        personas = db.session.scalars(
            select(AITeacherPersona).order_by(AITeacherPersona.subject_id, AITeacherPersona.name)
        )
        return [_serialize_persona(item) for item in personas]

    def teaching_context(self, schedule_entry_id: str) -> dict[str, Any]:
        entry = db.session.get(ScheduledClass, schedule_entry_id)
        if (
            entry is None
            or entry.activity_type != "topic"
            or entry.status not in {"scheduled", "completed"}
        ):
            raise NotFoundError("Active scheduled syllabus topic not found")
        plan = self._get_plan(str(entry.schedule_plan_id))
        if not plan.is_current:
            raise NotFoundError("Active scheduled syllabus topic not found")
        version = self._select_version(str(plan.syllabus_version_id))
        nodes = self._syllabus_nodes(str(version.id))
        node_by_id = {str(node.id): node for node in nodes}
        topic = node_by_id.get(str(entry.syllabus_topic_id))
        if topic is None:
            raise NotFoundError("Scheduled topic is missing from its approved syllabus")
        parent_ids = {
            str(node.id): str(node.parent_id) if node.parent_id else None for node in nodes
        }
        subject = self._ancestor_of_type(topic, "subject", node_by_id, parent_ids)
        if subject is None:
            raise ValidationError("Scheduled topic has no subject in the approved syllabus")

        descendants: list[PublishedSyllabusNode] = []
        child_nodes: dict[str, list[PublishedSyllabusNode]] = {}
        for node in nodes:
            if node.parent_id is not None:
                child_nodes.setdefault(str(node.parent_id), []).append(node)
        pending = list(child_nodes.get(str(topic.id), []))
        while pending:
            pending.sort(key=lambda node: (node.display_order, node.code))
            node = pending.pop(0)
            descendants.append(node)
            pending.extend(child_nodes.get(str(node.id), []))

        persona = (
            db.session.get(AITeacherPersona, entry.teacher_persona_id)
            if entry.teacher_persona_id
            else db.session.scalar(
                select(AITeacherPersona).where(
                    AITeacherPersona.subject_id == subject.id,
                    AITeacherPersona.is_active.is_(True),
                )
            )
        )
        if persona is None or not persona.is_active:
            raise ConflictError("No active AI teacher is assigned to this subject")
        topic_data = {
            "title": topic.title,
            "official_wording": topic.official_wording,
            "source_pages": list(topic.source_pages or []),
            "source_excerpt": topic.source_excerpt,
        }
        subtopic_data = [
            {
                "title": node.title,
                "official_wording": node.official_wording,
                "source_pages": list(node.source_pages or []),
                "source_excerpt": node.source_excerpt,
            }
            for node in descendants
        ]
        return {
            "teacher": _serialize_persona(persona),
            "subject": {"id": str(subject.id), "title": subject.title},
            "topic": topic_data,
            "subtopics": subtopic_data,
            "instructions": build_teacher_instructions(
                _serialize_persona(persona), topic_data, subtopic_data
            ),
        }

    def create_persona(self, payload: TeacherPersonaCreate, user_id: str) -> dict[str, Any]:
        subject = db.session.scalar(
            select(PublishedSyllabusNode)
            .join(
                OfficialSyllabusVersion,
                OfficialSyllabusVersion.id == PublishedSyllabusNode.version_id,
            )
            .where(
                PublishedSyllabusNode.id == payload.subject_id,
                PublishedSyllabusNode.node_type == "subject",
                OfficialSyllabusVersion.status == "approved",
                OfficialSyllabusVersion.is_current.is_(True),
            )
        )
        if subject is None:
            raise ValidationError("The assigned subject is not in the published syllabus")
        existing = db.session.scalar(
            select(AITeacherPersona).where(AITeacherPersona.subject_id == payload.subject_id)
        )
        if existing is not None:
            raise ConflictError("An AI teacher persona is already assigned to this subject")
        persona = AITeacherPersona(
            id=new_uuid(),
            subject_id=payload.subject_id,
            name=payload.name,
            teaching_specialization=payload.teaching_specialization,
            teaching_methodology=payload.teaching_methodology,
            communication_style=payload.communication_style,
            language_capabilities=list(payload.language_capabilities),
            teaching_depth=payload.teaching_depth,
            recommended_lesson_minutes=payload.recommended_lesson_minutes,
            exam_preparation_expertise=payload.exam_preparation_expertise,
            created_by=user_id,
        )
        db.session.add(persona)
        db.session.commit()
        return _serialize_persona(persona)

    def update_persona(self, persona_id: str, payload: TeacherPersonaUpdate) -> dict[str, Any]:
        persona = db.session.get(AITeacherPersona, persona_id)
        if persona is None:
            raise NotFoundError("AI teacher persona not found")
        subject = db.session.scalar(
            select(PublishedSyllabusNode)
            .join(
                OfficialSyllabusVersion,
                OfficialSyllabusVersion.id == PublishedSyllabusNode.version_id,
            )
            .where(
                PublishedSyllabusNode.id == payload.subject_id,
                PublishedSyllabusNode.node_type == "subject",
                OfficialSyllabusVersion.status == "approved",
                OfficialSyllabusVersion.is_current.is_(True),
            )
        )
        if subject is None:
            raise ValidationError("The assigned subject is not in the published syllabus")
        existing = db.session.scalar(
            select(AITeacherPersona).where(
                AITeacherPersona.subject_id == payload.subject_id,
                AITeacherPersona.id != persona.id,
            )
        )
        if existing is not None:
            raise ConflictError("An AI teacher persona is already assigned to this subject")
        for key, value in payload.model_dump().items():
            setattr(persona, key, value)
        db.session.commit()
        return _serialize_persona(persona)

    def set_dependencies(
        self,
        version_id: str,
        topic_id: str,
        dependency_ids: list[str],
        user_id: str,
    ) -> dict[str, Any]:
        nodes = self._syllabus_nodes(version_id)
        by_id = {str(node.id): node for node in nodes}
        if topic_id not in by_id or by_id[topic_id].node_type not in {"topic", "subtopic"}:
            raise NotFoundError("Topic was not found in the specified syllabus version")
        invalid = [
            item
            for item in dependency_ids
            if item not in by_id or by_id[item].node_type not in {"topic", "subtopic"}
        ]
        if invalid:
            raise ValidationError(
                "Every prerequisite must be a topic in the same syllabus version",
                details={"topic_ids": invalid},
            )
        if topic_id in dependency_ids:
            raise ValidationError("A topic cannot depend on itself")

        db.session.execute(
            sqlalchemy_delete(SyllabusTopicDependency).where(
                SyllabusTopicDependency.syllabus_version_id == version_id,
                SyllabusTopicDependency.topic_id == topic_id,
            )
        )
        db.session.add_all(
            [
                SyllabusTopicDependency(
                    syllabus_version_id=version_id,
                    topic_id=topic_id,
                    depends_on_topic_id=dependency_id,
                    created_by=user_id,
                )
                for dependency_id in dependency_ids
            ]
        )
        db.session.commit()
        return {"topic_id": topic_id, "depends_on_topic_ids": dependency_ids}

    def preview(self, payload: ScheduleConfig, user_id: str) -> dict[str, Any]:
        version = self._select_version(payload.syllabus_version_id)
        active_plan = self._current_plan(payload.cohort, payload.learning_path)
        replaces = None
        if payload.replaces_schedule_id:
            replaces = db.session.get(SyllabusSchedulePlan, payload.replaces_schedule_id)
            if (
                replaces is None
                or not replaces.is_current
                or replaces.cohort != payload.cohort
                or replaces.learning_path != payload.learning_path
            ):
                raise ValidationError(
                    "The schedule selected for replacement is not current for this learning path"
                )
        elif active_plan is not None:
            raise ConflictError(
                "A published schedule already exists; specify it for replacement",
                code="active_schedule_exists",
                details={"current_schedule_id": str(active_plan.id)},
            )

        result = self._build_result(
            payload, version, ignore_plan_id=str(replaces.id) if replaces else None
        )
        plan = SyllabusSchedulePlan(
            id=new_uuid(),
            syllabus_version_id=version.id,
            exam_date=payload.exam_date,
            learning_start_date=payload.learning_start_date,
            learning_path=payload.learning_path,
            cohort=payload.cohort,
            subject_priorities=payload.subject_priorities,
            topic_overrides=[
                item.model_dump(exclude_none=True) for item in payload.topic_overrides
            ],
            conflicts=result.conflicts,
            status="draft",
            revision_of_id=str(replaces.id) if replaces else None,
            created_by=user_id,
        )
        db.session.add(plan)
        db.session.flush()
        db.session.add_all(
            [
                ScheduledClass(
                    id=new_uuid(),
                    lesson_id=None,
                    cohort=item["cohort"],
                    learning_path=item["learning_path"],
                    scheduled_date=date.fromisoformat(item["scheduled_date"]),
                    session_number=1,
                    status="draft",
                    schedule_plan_id=plan.id,
                    syllabus_topic_id=item["topic_id"],
                    subject_id=item["subject_id"],
                    activity_type=item["activity_type"],
                    title=item["title"],
                    duration_minutes=item["duration_minutes"],
                    teacher_persona_id=item["teacher_persona_id"],
                    preparation_due_date=date.fromisoformat(item["preparation_due_date"]),
                )
                for item in result.entries
            ]
        )
        db.session.commit()
        response = _serialize_plan(plan)
        response["feasibility"] = result.to_dict()
        return response

    def recalculate(self, plan_id: str) -> dict[str, Any]:
        plan = self._get_plan(plan_id)
        if plan.status != "draft":
            raise ConflictError("Only a draft schedule can be recalculated")
        payload = ScheduleConfig(
            syllabus_version_id=str(plan.syllabus_version_id),
            exam_date=plan.exam_date,
            learning_start_date=plan.learning_start_date,
            learning_path=plan.learning_path,
            cohort=plan.cohort,
            subject_priorities=plan.subject_priorities or {},
            topic_overrides=plan.topic_overrides or [],
            replaces_schedule_id=str(plan.revision_of_id) if plan.revision_of_id else None,
        )
        version = self._select_version(str(plan.syllabus_version_id))
        result = self._build_result(
            payload,
            version,
            ignore_plan_id=str(plan.revision_of_id) if plan.revision_of_id else None,
        )
        db.session.execute(
            sqlalchemy_delete(ScheduledClass).where(ScheduledClass.schedule_plan_id == plan.id)
        )
        plan.conflicts = result.conflicts
        self._add_entries(plan, result)
        db.session.commit()
        response = _serialize_plan(plan)
        response["feasibility"] = result.to_dict()
        return response

    def get_plan(self, plan_id: str) -> dict[str, Any]:
        return _serialize_plan(self._get_plan(plan_id))

    def list_plans(
        self, *, cohort: str = "default", learning_path: str = "group2"
    ) -> list[dict[str, Any]]:
        plans = db.session.scalars(
            select(SyllabusSchedulePlan)
            .where(
                SyllabusSchedulePlan.cohort == cohort,
                SyllabusSchedulePlan.learning_path == learning_path,
            )
            .order_by(SyllabusSchedulePlan.created_at.desc())
        )
        return [_serialize_plan(plan) for plan in plans]

    def publish(self, plan_id: str, user_id: str) -> dict[str, Any]:
        plan = self._get_plan(plan_id)
        if plan.status != "draft":
            raise ConflictError("Only a draft schedule can be published")
        current_plan = self._current_plan(plan.cohort, plan.learning_path)
        if plan.revision_of_id:
            if current_plan is None or str(current_plan.id) != str(plan.revision_of_id):
                raise ConflictError(
                    "The active schedule changed after this draft was created",
                    code="active_schedule_changed",
                )
        elif current_plan is not None:
            raise ConflictError(
                "A schedule was published after this draft was created",
                code="active_schedule_changed",
                details={"current_schedule_id": str(current_plan.id)},
            )
        version = self._select_version(str(plan.syllabus_version_id))
        payload = ScheduleConfig(
            syllabus_version_id=str(plan.syllabus_version_id),
            exam_date=plan.exam_date,
            learning_start_date=plan.learning_start_date,
            learning_path=plan.learning_path,
            cohort=plan.cohort,
            subject_priorities=plan.subject_priorities or {},
            topic_overrides=plan.topic_overrides or [],
            replaces_schedule_id=str(plan.revision_of_id) if plan.revision_of_id else None,
        )
        result = self._build_result(
            payload,
            version,
            ignore_plan_id=str(plan.revision_of_id) if plan.revision_of_id else None,
        )
        if not result.feasible:
            plan.conflicts = result.conflicts
            db.session.commit()
            raise ConflictError(
                "The schedule is infeasible and cannot be published",
                code="schedule_infeasible",
                details=result.to_dict(),
            )

        entries = list(
            db.session.scalars(
                select(ScheduledClass).where(ScheduledClass.schedule_plan_id == plan.id)
            )
        )
        expected_entries = {
            (
                item["scheduled_date"],
                item["topic_id"],
                item["activity_type"],
                item["title"],
                item["duration_minutes"],
                item["teacher_persona_id"],
                item["preparation_due_date"],
            )
            for item in result.entries
        }
        actual_entries = {
            (
                item.scheduled_date.isoformat(),
                str(item.syllabus_topic_id) if item.syllabus_topic_id else None,
                item.activity_type,
                item.title,
                item.duration_minutes,
                str(item.teacher_persona_id) if item.teacher_persona_id else None,
                item.preparation_due_date.isoformat() if item.preparation_due_date else None,
            )
            for item in entries
        }
        if actual_entries != expected_entries:
            raise ConflictError(
                "The draft entries are stale; recalculate the schedule before publishing",
                code="schedule_stale",
            )
        if plan.revision_of_id:
            previous = self._get_plan(str(plan.revision_of_id))
            previous.is_current = False
            previous.status = "archived"
            db.session.execute(
                db.update(ScheduledClass)
                .where(ScheduledClass.schedule_plan_id == previous.id)
                .values(status="cancelled")
            )
        plan.status = "published"
        plan.is_current = True
        plan.published_by = user_id
        plan.published_at = datetime.now(UTC)
        for entry in entries:
            entry.status = "scheduled"
        db.session.commit()
        return _serialize_plan(plan)

    def student_calendar(
        self,
        profile_id: str,
        *,
        start_date: date,
        end_date: date,
        learning_path: str = "group2",
        cohort: str = "default",
    ) -> dict[str, Any]:
        if end_date < start_date or (end_date - start_date).days > 366:
            raise ValidationError("Calendar date range must be valid and at most 367 days")
        plan = self._current_plan(cohort, learning_path)
        if plan is None:
            return {
                "schedule_id": None,
                "entries": [],
                "completed_topics": 0,
                "pending_topics": 0,
                "syllabus_coverage_percent": 0,
            }
        entries = list(
            db.session.scalars(
                select(ScheduledClass)
                .where(
                    ScheduledClass.schedule_plan_id == plan.id,
                    ScheduledClass.scheduled_date >= start_date,
                    ScheduledClass.scheduled_date <= end_date,
                    ScheduledClass.status != "cancelled",
                )
                .order_by(ScheduledClass.scheduled_date, ScheduledClass.start_time)
            )
        )
        subject_names = _subject_names(entries)
        persona_names = _persona_names(entries)
        current_topics = list(
            db.session.scalars(
                select(ScheduledClass).where(
                    ScheduledClass.schedule_plan_id == plan.id,
                    ScheduledClass.activity_type == "topic",
                    ScheduledClass.status != "cancelled",
                )
            )
        )
        relevant_entry_ids = {item.id for item in entries} | {item.id for item in current_topics}
        progress_by_entry = {
            item.schedule_entry_id: item
            for item in db.session.scalars(
                select(StudentScheduleProgress).where(
                    StudentScheduleProgress.profile_id == profile_id,
                    StudentScheduleProgress.schedule_entry_id.in_(relevant_entry_ids or {""}),
                )
            )
        }
        done = sum(
            1
            for item in current_topics
            if progress_by_entry.get(item.id) is not None
            and progress_by_entry[item.id].status == "completed"
            and progress_by_entry[item.id].completion_confirmed
        )
        total = len(current_topics)
        return {
            "schedule_id": str(plan.id),
            "syllabus_version_id": str(plan.syllabus_version_id),
            "exam_date": plan.exam_date.isoformat(),
            "entries": [
                _serialize_class(
                    item,
                    progress_by_entry.get(item.id),
                    subject_name=subject_names.get(item.subject_id),
                    teacher_persona_name=persona_names.get(item.teacher_persona_id),
                )
                for item in entries
            ],
            "completed_topics": done,
            "pending_topics": total - done,
            "syllabus_coverage_percent": round((done * 100 / total), 2) if total else 0,
        }

    def set_completion(
        self, profile_id: str, schedule_entry_id: str, completed: bool
    ) -> dict[str, Any]:
        entry = db.session.get(ScheduledClass, schedule_entry_id)
        if entry is None or entry.status not in {"scheduled", "completed"}:
            raise NotFoundError("Active scheduled class not found")
        plan = self._get_plan(str(entry.schedule_plan_id))
        if not plan.is_current or entry.activity_type != "topic":
            raise ValidationError("Only a topic in the active schedule can be marked complete")
        if completed:
            raise ValidationError(
                "Complete the topic through its classroom so required sections can be verified"
            )
        progress = db.session.scalar(
            select(StudentScheduleProgress).where(
                StudentScheduleProgress.profile_id == profile_id,
                StudentScheduleProgress.schedule_entry_id == entry.id,
            )
        )
        if progress is None:
            progress = StudentScheduleProgress(
                profile_id=profile_id,
                schedule_entry_id=entry.id,
                status="completed" if completed else "pending",
                completed_at=datetime.now(UTC) if completed else None,
            )
            db.session.add(progress)
        else:
            progress.status = "pending"
            progress.completed_at = None
            progress.completion_confirmed = False
            progress.reviewed_section_keys = []
            progress.completed_section_keys = []
        db.session.commit()
        return _serialize_class(entry, progress)

    def _build_result(
        self,
        payload: ScheduleConfig,
        version: OfficialSyllabusVersion,
        *,
        ignore_plan_id: str | None,
    ) -> SchedulingResult:
        nodes = self._syllabus_nodes(str(version.id))
        node_by_id = {str(node.id): node for node in nodes}
        parent_ids: dict[str, str | None] = {
            str(node.id): str(node.parent_id) if node.parent_id else None for node in nodes
        }
        overrides = {item.topic_id: item for item in payload.topic_overrides}
        invalid_overrides = sorted(set(overrides) - set(node_by_id))
        if invalid_overrides:
            raise ValidationError(
                "Schedule overrides reference nodes outside the active syllabus",
                details={"topic_ids": invalid_overrides},
            )
        non_topic_overrides = sorted(
            topic_id
            for topic_id in overrides
            if node_by_id[topic_id].node_type not in {"topic", "subtopic"}
        )
        if non_topic_overrides:
            raise ValidationError(
                "Schedule overrides may only target syllabus topics or subtopics",
                details={"topic_ids": non_topic_overrides},
            )
        subject_ids = {str(node.id) for node in nodes if node.node_type == "subject"}
        unknown_priority_subjects = sorted(set(payload.subject_priorities) - subject_ids)
        if unknown_priority_subjects:
            raise ValidationError(
                "Subject priorities must reference subjects in the selected syllabus",
                details={"subject_ids": unknown_priority_subjects},
            )
        dependencies: dict[str, list[str]] = {}
        for dependency in db.session.scalars(
            select(SyllabusTopicDependency).where(
                SyllabusTopicDependency.syllabus_version_id == version.id
            )
        ):
            dependencies.setdefault(str(dependency.topic_id), []).append(
                str(dependency.depends_on_topic_id)
            )
        personas = {
            str(persona.subject_id): persona
            for persona in db.session.scalars(
                select(AITeacherPersona).where(AITeacherPersona.is_active.is_(True))
            )
        }
        assigned_subject_ids = set(personas)
        candidates: list[TopicCandidate] = []
        for node in nodes:
            if node.node_type not in {"topic", "subtopic"}:
                continue
            subject = self._ancestor_of_type(node, "subject", node_by_id, parent_ids)
            if subject is None:
                raise ValidationError(
                    "A syllabus topic has no parent subject",
                    details={"topic_id": str(node.id)},
                )
            node_id = str(node.id)
            subject_id = str(subject.id)
            override = overrides.get(node_id)
            metadata = node.node_metadata or {}
            if not isinstance(metadata, dict):
                raise ValidationError(
                    "Syllabus topic metadata must be a JSON object",
                    details={"topic_id": node_id},
                )
            complexity = (
                override.complexity
                if override and override.complexity
                else str(metadata.get("complexity", "medium")).lower()
            )
            if complexity not in {"easy", "medium", "hard"}:
                raise ValidationError(
                    "Syllabus topic complexity must be easy, medium, or hard",
                    details={"topic_id": node_id, "complexity": complexity},
                )
            importance = (
                override.importance
                if override and override.importance is not None
                else _to_float(metadata.get("importance", 0))
            )
            persona = personas.get(subject_id)
            duration = (
                override.duration_minutes
                if override and override.duration_minutes
                else node.duration_minutes
                or (persona.recommended_lesson_minutes if persona else 60)
            )
            if duration <= 0:
                raise ValidationError(
                    "Syllabus topic duration must be a positive number of minutes",
                    details={"topic_id": node_id},
                )
            candidates.append(
                TopicCandidate(
                    id=node_id,
                    subject_id=subject_id,
                    subject_name=subject.title,
                    title=node.title,
                    duration_minutes=duration,
                    complexity=complexity,
                    importance=importance,
                    display_order=node.display_order,
                    dependencies=tuple(sorted(dependencies.get(node_id, []))),
                    teacher_persona_id=str(persona.id) if persona else None,
                )
            )

        occupied_query = select(ScheduledClass.scheduled_date).where(
            ScheduledClass.cohort == payload.cohort,
            ScheduledClass.learning_path == payload.learning_path,
            ScheduledClass.status.in_(["scheduled", "in_progress", "completed"]),
        )
        if ignore_plan_id:
            occupied_query = occupied_query.where(ScheduledClass.schedule_plan_id != ignore_plan_id)
        occupied: set[date] = set(db.session.scalars(occupied_query))
        result = plan_schedule(
            candidates,
            learning_start_date=payload.learning_start_date,
            exam_date=payload.exam_date,
            learning_path=payload.learning_path,
            cohort=payload.cohort,
            subject_priorities=payload.subject_priorities,
            unavailable_dates=occupied,
        )
        missing_personas = sorted(
            {
                candidate.subject_id
                for candidate in candidates
                if candidate.subject_id not in assigned_subject_ids
            }
        )
        if missing_personas:
            result = SchedulingResult(
                entries=result.entries,
                conflicts=[
                    *result.conflicts,
                    {
                        "code": "missing_subject_teacher",
                        "message": (
                            "Assign an active AI teacher persona to every scheduled subject."
                        ),
                        "subject_ids": missing_personas,
                    },
                ],
                available_teaching_days=result.available_teaching_days,
                required_topic_count=result.required_topic_count,
                scheduled_topic_count=result.scheduled_topic_count,
                unscheduled_topic_ids=result.unscheduled_topic_ids,
                revision_dates=result.revision_dates,
            )
        return result

    def _add_entries(self, plan: SyllabusSchedulePlan, result: SchedulingResult) -> None:
        db.session.add_all(
            [
                ScheduledClass(
                    id=new_uuid(),
                    lesson_id=None,
                    cohort=item["cohort"],
                    learning_path=item["learning_path"],
                    scheduled_date=date.fromisoformat(item["scheduled_date"]),
                    session_number=1,
                    status="draft",
                    schedule_plan_id=plan.id,
                    syllabus_topic_id=item["topic_id"],
                    subject_id=item["subject_id"],
                    activity_type=item["activity_type"],
                    title=item["title"],
                    duration_minutes=item["duration_minutes"],
                    teacher_persona_id=item["teacher_persona_id"],
                    preparation_due_date=date.fromisoformat(item["preparation_due_date"]),
                )
                for item in result.entries
            ]
        )

    def _select_version(self, version_id: str | None) -> OfficialSyllabusVersion:
        if version_id:
            requested_version = db.session.get(OfficialSyllabusVersion, version_id)
            if requested_version is None or requested_version.status != "approved":
                raise NotFoundError("Approved syllabus version not found")
            return requested_version
        active_version: OfficialSyllabusVersion | None = db.session.scalar(
            select(OfficialSyllabusVersion).where(
                OfficialSyllabusVersion.is_current.is_(True),
                OfficialSyllabusVersion.status == "approved",
            )
        )
        if active_version is None:
            raise ConflictError("There is no active approved syllabus version")
        return active_version

    @staticmethod
    def _syllabus_nodes(version_id: str) -> list[PublishedSyllabusNode]:
        version = db.session.get(OfficialSyllabusVersion, version_id)
        if version is None or version.status != "approved":
            raise NotFoundError("Approved syllabus version not found")
        return list(
            db.session.scalars(
                select(PublishedSyllabusNode)
                .where(PublishedSyllabusNode.version_id == version_id)
                .order_by(PublishedSyllabusNode.display_order, PublishedSyllabusNode.code)
            )
        )

    @staticmethod
    def _ancestor_of_type(
        node: PublishedSyllabusNode,
        expected_type: str,
        node_by_id: dict[str, PublishedSyllabusNode],
        parent_ids: dict[str, str | None],
    ) -> PublishedSyllabusNode | None:
        parent_id = parent_ids[str(node.id)]
        while parent_id is not None:
            parent = node_by_id.get(parent_id)
            if parent is None:
                return None
            if parent.node_type == expected_type:
                return parent
            parent_id = parent_ids.get(parent_id)
        return None

    def _current_plan(self, cohort: str, learning_path: str) -> SyllabusSchedulePlan | None:
        return db.session.scalar(
            select(SyllabusSchedulePlan).where(
                SyllabusSchedulePlan.cohort == cohort,
                SyllabusSchedulePlan.learning_path == learning_path,
                SyllabusSchedulePlan.is_current.is_(True),
            )
        )

    def _get_plan(self, plan_id: str) -> SyllabusSchedulePlan:
        plan = db.session.get(SyllabusSchedulePlan, plan_id)
        if plan is None:
            raise NotFoundError("Schedule plan not found")
        return plan


def _to_float(value: Any) -> float:
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValidationError("Syllabus topic importance must be numeric")
    importance = float(value)
    if not isfinite(importance) or not 0 <= importance <= 100:
        raise ValidationError("Syllabus topic importance must be between 0 and 100")
    return importance


def _subject_names(entries: list[ScheduledClass]) -> dict[str | None, str]:
    subject_ids = {item.subject_id for item in entries if item.subject_id is not None}
    if not subject_ids:
        return {}
    subjects = db.session.scalars(
        select(PublishedSyllabusNode).where(
            PublishedSyllabusNode.id.in_(subject_ids),
            PublishedSyllabusNode.node_type == "subject",
        )
    )
    return {str(subject.id): subject.title for subject in subjects}


def _persona_names(entries: list[ScheduledClass]) -> dict[str | None, str]:
    persona_ids = {
        item.teacher_persona_id for item in entries if item.teacher_persona_id is not None
    }
    if not persona_ids:
        return {}
    personas = db.session.scalars(
        select(AITeacherPersona).where(AITeacherPersona.id.in_(persona_ids))
    )
    return {str(persona.id): persona.name for persona in personas}


__all__ = ["SchedulingService"]
