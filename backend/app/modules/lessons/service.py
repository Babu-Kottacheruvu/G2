"""Grounded lesson generation, durable job state, and human publication workflow."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from concurrent.futures import Executor
from datetime import UTC, date, datetime
from threading import Lock
from typing import Any

from sqlalchemy import func, select

from app.common.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.admin.models import (
    AdminAuditLog,
    ContentWorkflowEvent,
    GeneratedLessonRevision,
    PortalSetting,
)
from app.modules.lessons.inference import GroqLessonGenerator
from app.modules.lessons.models import ApprovedLessonReference, GeneratedLesson, LessonGenerationJob
from app.modules.lessons.prompts import PROMPT_VERSION
from app.modules.lessons.quality import validate_lesson_quality
from app.modules.lessons.schemas import (
    ApprovedReferenceCreate,
    BilingualLessonContent,
    ClassroomProgressUpdate,
    LessonEditRequest,
    LessonGenerationRequest,
    LessonReviewRequest,
)
from app.modules.official_syllabus.models import (
    OfficialNotificationPage,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    new_uuid,
)
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
)
from app.modules.teachers.models import AITeacherPersona


def _serialize_reference(reference: ApprovedLessonReference) -> dict[str, Any]:
    return {
        "id": str(reference.id),
        "title": reference.title,
        "source_type": reference.source_type,
        "authors": reference.authors,
        "url": reference.url,
        "pages": reference.pages or {},
        "language_code": reference.language_code,
        "is_approved": reference.is_approved,
        "created_at": reference.created_at.isoformat() if reference.created_at else None,
        "approved_at": reference.approved_at.isoformat() if reference.approved_at else None,
    }


def _serialize_job(job: LessonGenerationJob) -> dict[str, Any]:
    return {
        "id": str(job.id),
        "syllabus_version_id": str(job.syllabus_version_id),
        "topic_id": str(job.topic_id),
        "status": job.status,
        "generated_lesson_id": str(job.generated_lesson_id) if job.generated_lesson_id else None,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "model_name": job.model_name,
        "prompt_tokens": job.prompt_tokens,
        "completion_tokens": job.completion_tokens,
        "estimated_cost_usd": job.estimated_cost_usd,
        "attempt_count": job.attempt_count,
        "cached": job.cached,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }


def _serialize_lesson(lesson: GeneratedLesson) -> dict[str, Any]:
    return {
        "id": str(lesson.id),
        "syllabus_version_id": str(lesson.syllabus_version_id),
        "topic_id": str(lesson.topic_id),
        "subject_id": str(lesson.subject_id),
        "teacher_persona_id": str(lesson.teacher_persona_id) if lesson.teacher_persona_id else None,
        "generation_job_id": str(lesson.generation_job_id) if lesson.generation_job_id else None,
        "version_number": lesson.version_number,
        "content": lesson.content,
        "traceability": lesson.traceability,
        "source_catalog": lesson.source_catalog,
        "status": lesson.status,
        "workflow_state": lesson.workflow_state,
        "is_current": lesson.is_current,
        "prompt_version": lesson.prompt_version,
        "model_name": lesson.model_name,
        "prompt_tokens": lesson.prompt_tokens,
        "completion_tokens": lesson.completion_tokens,
        "estimated_cost_usd": lesson.estimated_cost_usd,
        "review_note": lesson.review_note,
        "approved_by": lesson.approved_by,
        "approved_at": lesson.approved_at.isoformat() if lesson.approved_at else None,
        "published_at": lesson.published_at.isoformat() if lesson.published_at else None,
        "created_at": lesson.created_at.isoformat() if lesson.created_at else None,
        "updated_at": lesson.updated_at.isoformat() if lesson.updated_at else None,
    }


def _ancestor(
    node: PublishedSyllabusNode,
    node_type: str,
    node_by_id: dict[str, PublishedSyllabusNode],
) -> PublishedSyllabusNode | None:
    parent_id = str(node.parent_id) if node.parent_id else None
    while parent_id:
        parent = node_by_id.get(parent_id)
        if parent is None:
            return None
        if parent.node_type == node_type:
            return parent
        parent_id = str(parent.parent_id) if parent.parent_id else None
    return None


class LessonGenerationService:
    def __init__(
        self,
        settings: Settings,
        generator: GroqLessonGenerator | None = None,
    ) -> None:
        self.settings = settings
        self._generator = generator
        self._submitted_jobs: set[str] = set()
        self._submitted_jobs_lock = Lock()

    def _generator_client(self) -> GroqLessonGenerator:
        if self._generator is None:
            self._generator = GroqLessonGenerator(self.settings)
        return self._generator

    def list_references(self, *, approved_only: bool = False) -> list[dict[str, Any]]:
        query = select(ApprovedLessonReference).order_by(
            ApprovedLessonReference.is_approved.desc(),
            ApprovedLessonReference.updated_at.desc(),
        )
        if approved_only:
            query = query.where(ApprovedLessonReference.is_approved.is_(True))
        references = db.session.scalars(query)
        return [_serialize_reference(item) for item in references]

    def list_teacher_personas(self, actor_id: str, actor_role: str) -> list[dict[str, Any]]:
        query = select(AITeacherPersona).where(AITeacherPersona.is_active.is_(True))
        if actor_role == "teacher":
            query = query.where(
                AITeacherPersona.subject_id.in_(self._teacher_subject_ids(actor_id))
            )
        personas = db.session.scalars(
            query.order_by(AITeacherPersona.subject_id, AITeacherPersona.name)
        )
        return [
            {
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
            for persona in personas
        ]

    def create_reference(self, payload: ApprovedReferenceCreate, user_id: str) -> dict[str, Any]:
        reference = ApprovedLessonReference(
            id=new_uuid(),
            title=payload.title,
            source_type=payload.source_type,
            authors=payload.authors,
            url=payload.url,
            content=payload.content,
            pages={str(page): text for page, text in payload.pages.items()},
            language_code=payload.language_code,
            created_by=user_id,
        )
        db.session.add(reference)
        db.session.commit()
        return _serialize_reference(reference)

    def approve_reference(self, reference_id: str, user_id: str) -> dict[str, Any]:
        reference = db.session.get(ApprovedLessonReference, reference_id)
        if reference is None:
            raise NotFoundError("Lesson reference not found")
        reference.is_approved = True
        reference.approved_by = user_id
        reference.approved_at = datetime.now(UTC)
        db.session.commit()
        return _serialize_reference(reference)

    def create_generation(
        self, payload: LessonGenerationRequest, user_id: str, user_role: str = "admin"
    ) -> tuple[dict[str, Any], bool]:
        generation_setting = db.session.get(PortalSetting, "lesson_generation_enabled")
        if generation_setting is not None and generation_setting.value is False:
            raise ConflictError("Lesson generation is disabled by an administrator")
        prepared = self._prepare_context(payload)
        self._assert_subject_access(user_id, user_role, prepared["subject"]["id"])
        fingerprint = self._fingerprint(payload, prepared)
        job = LessonGenerationJob(
            id=new_uuid(),
            syllabus_version_id=payload.syllabus_version_id,
            topic_id=payload.topic_id,
            teacher_persona_id=payload.teacher_persona_id,
            request_payload=payload.model_dump(mode="json"),
            status="queued",
            created_by=user_id,
            model_name=self.settings.groq_lesson_model,
        )
        cached_lesson = db.session.scalar(
            select(GeneratedLesson)
            .where(
                GeneratedLesson.generation_fingerprint == fingerprint,
                GeneratedLesson.status.in_(("approved", "published")),
                GeneratedLesson.is_current.is_(True),
            )
            .order_by(GeneratedLesson.version_number.desc())
        )
        if cached_lesson is not None:
            job.status = "completed"
            job.generated_lesson_id = cached_lesson.id
            job.cached = True
            job.completed_at = datetime.now(UTC)
        db.session.add(job)
        if cached_lesson is None:
            self._record_workflow_transition(
                entity_type="generation_job",
                entity_id=str(job.id),
                from_state="DRAFT",
                to_state="GENERATING",
                actor_id=user_id,
            )
        db.session.commit()
        return _serialize_job(job), cached_lesson is None

    def submit_job(self, executor: Executor, app: Any, job_id: str) -> None:
        with self._submitted_jobs_lock:
            if job_id in self._submitted_jobs:
                return
            self._submitted_jobs.add(job_id)
        try:
            executor.submit(self._run_job_and_release, app, job_id)
        except Exception:
            with self._submitted_jobs_lock:
                self._submitted_jobs.discard(job_id)
            raise

    def _run_job_and_release(self, app: Any, job_id: str) -> None:
        try:
            self.run_job(app, job_id)
        finally:
            with self._submitted_jobs_lock:
                self._submitted_jobs.discard(job_id)

    def ensure_job_submitted(self, executor: Executor, app: Any, job_id: str) -> None:
        job = db.session.get(LessonGenerationJob, job_id)
        if job is None:
            raise NotFoundError("Lesson generation job not found")
        if job.status == "queued":
            self.submit_job(executor, app, job_id)
            return
        if job.status != "running" or job.started_at is None:
            return
        started_at = job.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=UTC)
        stale_after_seconds = self.settings.lesson_generation_timeout_seconds * 2 + 60
        if (datetime.now(UTC) - started_at).total_seconds() > stale_after_seconds:
            job.status = "queued"
            job.started_at = None
            db.session.commit()
            self.submit_job(executor, app, job_id)

    def run_job(self, app: Any, job_id: str) -> None:
        """Run in the executor's application context; persist failure state for polling."""
        with app.app_context():
            job = db.session.get(LessonGenerationJob, job_id)
            if job is None or job.status != "queued":
                return
            job.status = "running"
            job.started_at = datetime.now(UTC)
            db.session.commit()
            try:
                payload = LessonGenerationRequest.model_validate(job.request_payload)
                prepared = self._prepare_context(payload)
                fingerprint = self._fingerprint(payload, prepared)
                english = self._generator_client().generate_language(
                    language="en", **prepared["generation_inputs"]
                )
                job.prompt_tokens = english.prompt_tokens
                job.completion_tokens = english.completion_tokens
                job.attempt_count = english.attempts
                db.session.commit()
                telugu = self._generator_client().generate_language(
                    language="te", **prepared["generation_inputs"]
                )
                bilingual = BilingualLessonContent(english=english.content, telugu=telugu.content)
                traceability = validate_lesson_quality(
                    bilingual,
                    required_subtopic_ids=prepared["subtopic_ids"],
                    allowed_references=prepared["allowed_references"],
                )
                version_number = (
                    int(
                        db.session.scalar(
                            select(func.max(GeneratedLesson.version_number)).where(
                                GeneratedLesson.syllabus_version_id == payload.syllabus_version_id,
                                GeneratedLesson.topic_id == payload.topic_id,
                            )
                        )
                        or 0
                    )
                    + 1
                )
                prompt_tokens = english.prompt_tokens + telugu.prompt_tokens
                completion_tokens = english.completion_tokens + telugu.completion_tokens
                estimated_cost = self._estimate_cost(prompt_tokens, completion_tokens)
                lesson = GeneratedLesson(
                    id=new_uuid(),
                    syllabus_version_id=payload.syllabus_version_id,
                    topic_id=payload.topic_id,
                    subject_id=prepared["subject"]["id"],
                    teacher_persona_id=payload.teacher_persona_id,
                    generation_job_id=job.id,
                    version_number=version_number,
                    content=bilingual.model_dump(mode="json"),
                    traceability=traceability,
                    source_catalog=prepared["source_catalog"],
                    status="pending_review",
                    workflow_state="GENERATED",
                    generation_fingerprint=fingerprint,
                    prompt_version=PROMPT_VERSION,
                    model_name=self.settings.groq_lesson_model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    estimated_cost_usd=estimated_cost,
                    created_by=job.created_by,
                )
                db.session.add(lesson)
                db.session.flush()
                self._record_workflow_transition(
                    entity_type="generation_job",
                    entity_id=str(job.id),
                    from_state="GENERATING",
                    to_state="GENERATED",
                    actor_id=str(job.created_by),
                )
                self._record_workflow_transition(
                    entity_type="lesson",
                    entity_id=str(lesson.id),
                    from_state="GENERATING",
                    to_state="GENERATED",
                    actor_id=str(job.created_by),
                )
                job.generated_lesson_id = lesson.id
                job.status = "completed"
                job.prompt_tokens = prompt_tokens
                job.completion_tokens = completion_tokens
                job.estimated_cost_usd = estimated_cost
                job.attempt_count = english.attempts + telugu.attempts
                job.completed_at = datetime.now(UTC)
                db.session.commit()
            except Exception as exc:
                db.session.rollback()
                job = db.session.get(LessonGenerationJob, job_id)
                if job is None:
                    return
                job.status = "failed"
                job.error_code = getattr(exc, "code", "lesson_generation_failed")
                job.error_message = (
                    exc.message
                    if isinstance(exc, AppError)
                    else "Lesson generation failed during validation or persistence."
                )
                job.completed_at = datetime.now(UTC)
                db.session.commit()

    def get_job(self, job_id: str) -> dict[str, Any]:
        job = db.session.get(LessonGenerationJob, job_id)
        if job is None:
            raise NotFoundError("Lesson generation job not found")
        result = _serialize_job(job)
        if job.generated_lesson_id:
            lesson = db.session.get(GeneratedLesson, job.generated_lesson_id)
            result["lesson"] = _serialize_lesson(lesson) if lesson else None
        return result

    def authorize_generation_job(self, job_id: str, actor_id: str, actor_role: str) -> None:
        job = db.session.get(LessonGenerationJob, job_id)
        if job is None:
            raise NotFoundError("Lesson generation job not found")
        if actor_role == "teacher":
            payload = LessonGenerationRequest.model_validate(job.request_payload)
            prepared = self._prepare_context(payload)
            self._assert_subject_access(actor_id, actor_role, prepared["subject"]["id"])

    def list_lessons(
        self, status: str | None = None, *, actor_id: str, actor_role: str
    ) -> list[dict[str, Any]]:
        query = select(GeneratedLesson).order_by(
            GeneratedLesson.updated_at.desc(), GeneratedLesson.id
        )
        if actor_role == "teacher":
            query = query.where(GeneratedLesson.subject_id.in_(self._teacher_subject_ids(actor_id)))
        if status:
            if status in {
                "draft",
                "generating",
                "generated",
                "under_review",
                "needs_revision",
                "approved",
                "published",
                "archived",
            }:
                query = query.where(GeneratedLesson.workflow_state == status.upper())
            else:
                query = query.where(GeneratedLesson.status == status)
        return [_serialize_lesson(item) for item in db.session.scalars(query)]

    def get_lesson(self, lesson_id: str, *, actor_id: str, actor_role: str) -> dict[str, Any]:
        lesson = db.session.get(GeneratedLesson, lesson_id)
        if lesson is None:
            raise NotFoundError("Generated lesson not found")
        self._assert_subject_access(actor_id, actor_role, str(lesson.subject_id))
        return _serialize_lesson(lesson)

    def update_lesson(
        self,
        lesson_id: str,
        payload: LessonEditRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        lesson = self._get_lesson(lesson_id)
        self._assert_subject_access(actor_id, actor_role, str(lesson.subject_id))
        if lesson.workflow_state not in {"GENERATED", "NEEDS_REVISION"}:
            raise ConflictError("Only a lesson draft can be edited")
        prepared = self._prepare_context(
            LessonGenerationRequest(
                syllabus_version_id=str(lesson.syllabus_version_id),
                topic_id=str(lesson.topic_id),
                teacher_persona_id=str(lesson.teacher_persona_id),
            )
        )
        content = payload.content
        traceability = validate_lesson_quality(
            content,
            required_subtopic_ids=prepared["subtopic_ids"],
            allowed_references=prepared["allowed_references"],
        )
        previous_revision = int(
            db.session.scalar(
                select(func.max(GeneratedLessonRevision.revision_number)).where(
                    GeneratedLessonRevision.lesson_id == lesson.id
                )
            )
            or 0
        )
        db.session.add(
            GeneratedLessonRevision(
                lesson_id=str(lesson.id),
                revision_number=previous_revision + 1,
                content=lesson.content,
                traceability=lesson.traceability,
                workflow_state=lesson.workflow_state,
                review_note=lesson.review_note,
                actor_id=actor_id,
            )
        )
        lesson.content = content.model_dump(mode="json")
        lesson.traceability = traceability
        lesson.status = (
            "rejected" if lesson.workflow_state == "NEEDS_REVISION" else "pending_review"
        )
        lesson.review_note = payload.reviewer_note
        lesson.approved_by = None
        lesson.approved_at = None
        db.session.commit()
        return _serialize_lesson(lesson)

    def approve_lesson(
        self,
        lesson_id: str,
        payload: LessonReviewRequest,
        reviewer_id: str,
        reviewer_role: str = "admin",
    ) -> dict[str, Any]:
        if reviewer_role != "admin":
            raise ForbiddenError("Only administrators can approve lesson content")
        lesson = self._get_lesson(lesson_id)
        self._assert_subject_access(reviewer_id, reviewer_role, str(lesson.subject_id))
        if lesson.workflow_state != "UNDER_REVIEW":
            raise ConflictError("Only a pending lesson draft can be approved")
        if not (lesson.traceability or {}).get("publishable", False):
            raise ConflictError("Resolve lesson traceability and quality findings before approval")
        lesson.status = "approved"
        lesson.workflow_state = "APPROVED"
        lesson.approved_by = reviewer_id
        lesson.approved_at = datetime.now(UTC)
        lesson.review_note = payload.reviewer_note
        lesson.is_current = False
        self._record_workflow_transition(
            entity_type="lesson",
            entity_id=str(lesson.id),
            from_state="UNDER_REVIEW",
            to_state="APPROVED",
            actor_id=reviewer_id,
            comments=payload.reviewer_note,
        )
        db.session.commit()
        return _serialize_lesson(lesson)

    def reject_lesson(
        self,
        lesson_id: str,
        payload: LessonReviewRequest,
        reviewer_id: str,
        reviewer_role: str = "admin",
    ) -> dict[str, Any]:
        if reviewer_role != "admin":
            raise ForbiddenError("Only administrators can request lesson revisions")
        lesson = self._get_lesson(lesson_id)
        self._assert_subject_access(reviewer_id, reviewer_role, str(lesson.subject_id))
        if lesson.workflow_state != "UNDER_REVIEW":
            raise ConflictError("Only a submitted lesson can be returned for revision")
        previous_state = lesson.workflow_state
        lesson.status = "rejected"
        lesson.workflow_state = "NEEDS_REVISION"
        lesson.is_current = False
        lesson.approved_by = reviewer_id
        lesson.review_note = payload.reviewer_note
        self._record_workflow_transition(
            entity_type="lesson",
            entity_id=str(lesson.id),
            from_state=previous_state,
            to_state="NEEDS_REVISION",
            actor_id=reviewer_id,
            comments=payload.reviewer_note,
        )
        db.session.commit()
        return _serialize_lesson(lesson)

    def publish_lesson(
        self,
        lesson_id: str,
        publisher_id: str,
        publisher_role: str = "admin",
    ) -> dict[str, Any]:
        if publisher_role != "admin":
            raise ForbiddenError("Only administrators can publish lesson content")
        lesson = self._get_lesson(lesson_id)
        self._assert_subject_access(publisher_id, publisher_role, str(lesson.subject_id))
        if (
            lesson.workflow_state != "APPROVED"
            or lesson.status != "approved"
            or not lesson.approved_by
            or not lesson.approved_at
        ):
            raise ConflictError("Only an explicitly approved lesson can be published")
        if not (lesson.traceability or {}).get("publishable", False):
            raise ConflictError("Lesson traceability is not complete enough to publish")
        active_lessons = db.session.scalars(
            select(GeneratedLesson).where(
                GeneratedLesson.syllabus_version_id == lesson.syllabus_version_id,
                GeneratedLesson.topic_id == lesson.topic_id,
                GeneratedLesson.is_current.is_(True),
            )
        )
        for previous in active_lessons:
            previous_state = previous.workflow_state
            previous.is_current = False
            previous.status = "archived"
            previous.workflow_state = "ARCHIVED"
            self._record_workflow_transition(
                entity_type="lesson",
                entity_id=str(previous.id),
                from_state=previous_state,
                to_state="ARCHIVED",
                actor_id=publisher_id,
            )
        lesson.status = "published"
        lesson.workflow_state = "PUBLISHED"
        lesson.is_current = True
        lesson.published_at = datetime.now(UTC)
        lesson.approved_by = lesson.approved_by or publisher_id
        self._record_workflow_transition(
            entity_type="lesson",
            entity_id=str(lesson.id),
            from_state="APPROVED",
            to_state="PUBLISHED",
            actor_id=publisher_id,
        )
        db.session.commit()
        return _serialize_lesson(lesson)

    def submit_lesson(
        self, lesson_id: str, *, actor_id: str, actor_role: str
    ) -> dict[str, Any]:
        lesson = self._get_lesson(lesson_id)
        self._assert_subject_access(actor_id, actor_role, str(lesson.subject_id))
        if lesson.workflow_state not in {"GENERATED", "NEEDS_REVISION"}:
            raise ConflictError("Only generated or revised lesson content can be submitted")
        previous_state = lesson.workflow_state
        lesson.workflow_state = "UNDER_REVIEW"
        lesson.status = "pending_review"
        lesson.review_note = None
        self._record_workflow_transition(
            entity_type="lesson",
            entity_id=str(lesson.id),
            from_state=previous_state,
            to_state="UNDER_REVIEW",
            actor_id=actor_id,
        )
        db.session.commit()
        return _serialize_lesson(lesson)

    def lesson_history(self, lesson_id: str, *, actor_id: str, actor_role: str) -> dict[str, Any]:
        lesson = self._get_lesson(lesson_id)
        self._assert_subject_access(actor_id, actor_role, str(lesson.subject_id))
        revisions = db.session.scalars(
            select(GeneratedLessonRevision)
            .where(GeneratedLessonRevision.lesson_id == lesson.id)
            .order_by(GeneratedLessonRevision.revision_number.desc())
        )
        events = db.session.scalars(
            select(ContentWorkflowEvent)
            .where(
                ContentWorkflowEvent.entity_type == "lesson",
                ContentWorkflowEvent.entity_id == lesson.id,
            )
            .order_by(ContentWorkflowEvent.created_at.desc())
        )
        return {
            "revisions": [
                {
                    "id": str(item.id),
                    "revision_number": item.revision_number,
                    "content": item.content,
                    "traceability": item.traceability,
                    "workflow_state": item.workflow_state,
                    "review_note": item.review_note,
                    "actor_id": str(item.actor_id),
                    "created_at": item.created_at.isoformat(),
                }
                for item in revisions
            ],
            "transitions": [
                {
                    "id": str(item.id),
                    "from_state": item.from_state,
                    "to_state": item.to_state,
                    "actor_id": str(item.actor_id),
                    "comments": item.comments,
                    "created_at": item.created_at.isoformat(),
                }
                for item in events
            ],
        }

    @staticmethod
    def _record_workflow_transition(
        *,
        entity_type: str,
        entity_id: str,
        from_state: str,
        to_state: str,
        actor_id: str,
        comments: str | None = None,
    ) -> None:
        db.session.add(
            ContentWorkflowEvent(
                entity_type=entity_type,
                entity_id=entity_id,
                from_state=from_state,
                to_state=to_state,
                actor_id=actor_id,
                comments=comments,
            )
        )
        db.session.add(
            AdminAuditLog(
                actor_id=actor_id,
                action=f"{entity_type}.{to_state.lower()}",
                entity_type=entity_type,
                entity_id=entity_id,
                old_values={"workflow_state": from_state},
                new_values={"workflow_state": to_state, "comments": comments},
            )
        )

    def active_lesson(
        self, profile_id: str, syllabus_version_id: str, topic_id: str
    ) -> dict[str, Any]:
        plan = self._current_student_plan()
        if plan is None or str(plan.syllabus_version_id) != syllabus_version_id:
            raise NotFoundError("No current classroom schedule exists for this syllabus version")
        entry = db.session.scalar(
            select(ScheduledClass).where(
                ScheduledClass.schedule_plan_id == plan.id,
                ScheduledClass.syllabus_topic_id == topic_id,
                ScheduledClass.activity_type == "topic",
                ScheduledClass.status.in_(("scheduled", "completed")),
            )
        )
        if entry is None:
            raise NotFoundError("No scheduled classroom exists for this syllabus topic")
        self._classroom_context(profile_id, str(entry.id))
        lesson = db.session.scalar(
            select(GeneratedLesson).where(
                GeneratedLesson.syllabus_version_id == syllabus_version_id,
                GeneratedLesson.topic_id == topic_id,
                GeneratedLesson.status == "published",
                GeneratedLesson.is_current.is_(True),
            )
        )
        if lesson is None:
            raise NotFoundError("No published lesson exists for this syllabus topic")
        serialized = _serialize_lesson(lesson)
        for language in ("english", "telugu"):
            serialized["content"][language]["quiz_questions"] = []
        return serialized

    def list_classroom_entries(self, profile_id: str) -> dict[str, Any]:
        plan = self._current_student_plan()
        if plan is None:
            return {"schedule_id": None, "syllabus_version_id": None, "entries": []}
        entries = list(
            db.session.scalars(
                select(ScheduledClass)
                .where(
                    ScheduledClass.schedule_plan_id == plan.id,
                    ScheduledClass.activity_type == "topic",
                    ScheduledClass.status.in_(("scheduled", "completed")),
                )
                .order_by(
                    ScheduledClass.scheduled_date,
                    ScheduledClass.start_time,
                    ScheduledClass.id,
                )
            )
        )
        entry_ids = [item.id for item in entries]
        progress_by_entry = {
            item.schedule_entry_id: item
            for item in db.session.scalars(
                select(StudentScheduleProgress).where(
                    StudentScheduleProgress.profile_id == profile_id,
                    StudentScheduleProgress.schedule_entry_id.in_(entry_ids or [""]),
                )
            )
        }
        nodes = list(
            db.session.scalars(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.version_id == plan.syllabus_version_id
                )
            )
        )
        node_by_id = {str(node.id): node for node in nodes}
        lessons = list(
            db.session.scalars(
                select(GeneratedLesson).where(
                    GeneratedLesson.syllabus_version_id == plan.syllabus_version_id,
                    GeneratedLesson.status == "published",
                    GeneratedLesson.is_current.is_(True),
                )
            )
        )
        lesson_by_topic = {str(lesson.topic_id): lesson for lesson in lessons}
        result: list[dict[str, Any]] = []
        earlier_topics_completed = True
        today = date.today()
        for entry in entries:
            topic_id = str(entry.syllabus_topic_id or "")
            topic = node_by_id.get(topic_id)
            subject = _ancestor(topic, "subject", node_by_id) if topic else None
            progress = progress_by_entry.get(entry.id)
            completed = bool(
                progress
                and progress.status == "completed"
                and progress.completion_confirmed
            )
            lesson = lesson_by_topic.get(topic_id)
            date_reached = entry.scheduled_date <= today
            unlocked = date_reached and earlier_topics_completed and lesson is not None
            result.append(
                {
                    "id": str(entry.id),
                    "topic_id": topic_id,
                    "title": entry.title or (topic.title if topic else "Scheduled topic"),
                    "subject_id": str(entry.subject_id) if entry.subject_id else None,
                    "subject_title": subject.title if subject else None,
                    "scheduled_date": entry.scheduled_date.isoformat(),
                    "duration_minutes": entry.duration_minutes,
                    "is_locked": not unlocked and not completed,
                    "has_published_lesson": lesson is not None,
                    "is_completed": completed,
                    "lesson_id": str(lesson.id) if lesson else None,
                }
            )
            earlier_topics_completed = earlier_topics_completed and completed
        return {
            "schedule_id": str(plan.id),
            "syllabus_version_id": str(plan.syllabus_version_id),
            "entries": result,
        }

    def get_classroom(
        self, profile_id: str, schedule_entry_id: str, language: str
    ) -> dict[str, Any]:
        entry, plan, progress, lesson, topic, subject = self._classroom_context(
            profile_id, schedule_entry_id
        )
        content_key = "english" if language == "en" else "telugu"
        content = lesson.content[content_key]
        teacher = (
            db.session.get(AITeacherPersona, lesson.teacher_persona_id)
            if lesson.teacher_persona_id
            else None
        )
        return {
            "schedule_entry_id": str(entry.id),
            "syllabus_version_id": str(plan.syllabus_version_id),
            "scheduled_date": entry.scheduled_date.isoformat(),
            "duration_minutes": entry.duration_minutes,
            "topic": {
                "id": str(topic.id),
                "title": topic.title,
                "official_wording": topic.official_wording,
                "source_pages": list(topic.source_pages or []),
            },
            "subject": {"id": str(subject.id), "title": subject.title},
            "teacher": (
                {
                    "name": teacher.name,
                    "specialization": teacher.teaching_specialization,
                    "methodology": teacher.teaching_methodology,
                }
                if teacher
                else None
            ),
            "lesson": {
                "id": str(lesson.id),
                "version_number": lesson.version_number,
                "content": content,
                "source_catalog": lesson.source_catalog or [],
            },
            "progress": self._serialize_classroom_progress(progress),
            "is_completed": bool(progress and progress.completion_confirmed),
            "required_section_keys": [
                section["section_key"]
                for section in lesson.content["english"]["sections"]
            ],
        }

    def save_classroom_progress(
        self,
        profile_id: str,
        schedule_entry_id: str,
        payload: ClassroomProgressUpdate,
    ) -> dict[str, Any]:
        entry, _plan, progress, lesson, _topic, _subject = self._classroom_context(
            profile_id, schedule_entry_id
        )
        required = {
            section["section_key"] for section in lesson.content["english"]["sections"]
        }
        selected = {
            "reviewed_section_keys": set(payload.reviewed_section_keys),
            "completed_section_keys": set(payload.completed_section_keys),
            "bookmarked_section_keys": set(payload.bookmarked_section_keys),
            "important_section_keys": set(payload.important_section_keys),
            "personal_notes": set(payload.personal_notes),
        }
        invalid = {
            key: sorted(values - required)
            for key, values in selected.items()
            if values - required
        }
        if invalid:
            raise ValidationError(
                "Classroom progress includes sections outside the published lesson",
                details={"unknown_section_keys": invalid},
            )
        if progress is None:
            progress = StudentScheduleProgress(
                profile_id=profile_id,
                schedule_entry_id=entry.id,
            )
            db.session.add(progress)
        if progress.completion_confirmed and (
            set(payload.reviewed_section_keys) != set(progress.reviewed_section_keys or [])
            or set(payload.completed_section_keys) != set(progress.completed_section_keys or [])
        ):
            raise ConflictError("Completed lesson section progress cannot be changed")
        progress.reviewed_section_keys = payload.reviewed_section_keys
        progress.completed_section_keys = payload.completed_section_keys
        progress.bookmarked = payload.bookmarked
        progress.bookmarked_section_keys = payload.bookmarked_section_keys
        progress.important_section_keys = payload.important_section_keys
        progress.personal_notes = payload.personal_notes
        db.session.commit()
        return self._serialize_classroom_progress(progress)

    def complete_classroom(
        self, profile_id: str, schedule_entry_id: str, *, confirmed: bool
    ) -> dict[str, Any]:
        if not confirmed:
            raise ValidationError("Explicit lesson completion confirmation is required")
        entry, _plan, progress, lesson, _topic, _subject = self._classroom_context(
            profile_id, schedule_entry_id
        )
        if progress is None:
            raise ConflictError(
                "Review and complete every required lesson section before completing the class"
            )
        required = {
            section["section_key"] for section in lesson.content["english"]["sections"]
        }
        reviewed = set(progress.reviewed_section_keys or [])
        completed = set(progress.completed_section_keys or [])
        if required - reviewed or required - completed:
            raise ConflictError(
                "Complete the required section checklist before finishing this lesson",
                details={
                    "missing_reviewed_sections": sorted(required - reviewed),
                    "missing_completed_sections": sorted(required - completed),
                },
            )
        progress.status = "completed"
        progress.completion_confirmed = True
        progress.completed_at = datetime.now(UTC)
        db.session.commit()
        return {
            "schedule_entry_id": str(entry.id),
            "status": progress.status,
            "completed_at": progress.completed_at.isoformat(),
            "quiz_unlocked": True,
        }

    def classroom_quiz(
        self,
        profile_id: str,
        schedule_entry_id: str,
        answers: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        _entry, _plan, progress, lesson, _topic, _subject = self._classroom_context(
            profile_id, schedule_entry_id
        )
        if progress is None or not progress.completion_confirmed:
            raise ForbiddenError("Complete the lesson before opening its topic quiz")
        questions = lesson.content["english"]["quiz_questions"]
        if answers is None:
            return {
                "questions": [
                    {
                        "id": str(index),
                        "question": question["question"],
                        "options": question["options"],
                    }
                    for index, question in enumerate(questions)
                ]
            }
        required_ids = {str(index) for index in range(len(questions))}
        if set(answers) != required_ids:
            raise ValidationError(
                "Submit one answer for every quiz question",
                details={"required_question_ids": sorted(required_ids)},
            )
        results = []
        score = 0
        for index, question in enumerate(questions):
            is_correct = answers[str(index)] == question["correct_option_id"]
            score += int(is_correct)
            results.append(
                {
                    "id": str(index),
                    "is_correct": is_correct,
                    "correct_option_id": question["correct_option_id"],
                    "explanation": question["explanation"],
                }
            )
        return {"score": score, "total": len(questions), "results": results}

    def _current_student_plan(self) -> SyllabusSchedulePlan | None:
        return db.session.scalar(
            select(SyllabusSchedulePlan)
            .join(
                OfficialSyllabusVersion,
                OfficialSyllabusVersion.id == SyllabusSchedulePlan.syllabus_version_id,
            )
            .where(
                SyllabusSchedulePlan.is_current.is_(True),
                SyllabusSchedulePlan.status == "published",
                SyllabusSchedulePlan.learning_path == "group2",
                SyllabusSchedulePlan.cohort == "default",
                OfficialSyllabusVersion.is_current.is_(True),
                OfficialSyllabusVersion.status == "approved",
            )
        )

    def _classroom_context(
        self, profile_id: str, schedule_entry_id: str
    ) -> tuple[
        ScheduledClass,
        SyllabusSchedulePlan,
        StudentScheduleProgress | None,
        GeneratedLesson,
        PublishedSyllabusNode,
        PublishedSyllabusNode,
    ]:
        entry = db.session.get(ScheduledClass, schedule_entry_id)
        if (
            entry is None
            or entry.activity_type != "topic"
            or entry.status not in {"scheduled", "completed"}
        ):
            raise NotFoundError("Active scheduled topic not found")
        plan = db.session.get(SyllabusSchedulePlan, entry.schedule_plan_id)
        if plan is None or not plan.is_current or plan.status != "published":
            raise NotFoundError("The scheduled topic is not part of the current published plan")
        active_plan = self._current_student_plan()
        if active_plan is None or str(active_plan.id) != str(plan.id):
            raise NotFoundError("The scheduled topic does not use the active approved syllabus")
        if entry.scheduled_date > date.today():
            raise ForbiddenError("This scheduled topic is locked until its class date")
        progress = db.session.scalar(
            select(StudentScheduleProgress).where(
                StudentScheduleProgress.profile_id == profile_id,
                StudentScheduleProgress.schedule_entry_id == entry.id,
            )
        )
        prior_entries = list(
            db.session.scalars(
                select(ScheduledClass).where(
                    ScheduledClass.schedule_plan_id == plan.id,
                    ScheduledClass.activity_type == "topic",
                    ScheduledClass.status.in_(("scheduled", "completed")),
                    ScheduledClass.scheduled_date < entry.scheduled_date,
                )
            )
        )
        prior_ids = [item.id for item in prior_entries]
        completed_prior_ids = set(
            db.session.scalars(
                select(StudentScheduleProgress.schedule_entry_id).where(
                    StudentScheduleProgress.profile_id == profile_id,
                    StudentScheduleProgress.schedule_entry_id.in_(prior_ids or [""]),
                    StudentScheduleProgress.status == "completed",
                    StudentScheduleProgress.completion_confirmed.is_(True),
                )
            )
        )
        if set(prior_ids) - completed_prior_ids:
            raise ForbiddenError("Complete earlier scheduled topics before opening this topic")
        lesson = db.session.scalar(
            select(GeneratedLesson).where(
                GeneratedLesson.syllabus_version_id == plan.syllabus_version_id,
                GeneratedLesson.topic_id == entry.syllabus_topic_id,
                GeneratedLesson.status == "published",
                GeneratedLesson.is_current.is_(True),
            )
        )
        if lesson is None:
            raise NotFoundError("A published lesson is not available for this scheduled topic")
        topic = db.session.get(PublishedSyllabusNode, entry.syllabus_topic_id)
        node_by_id = {
            str(node.id): node
            for node in db.session.scalars(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.version_id == plan.syllabus_version_id
                )
            )
        }
        subject = _ancestor(topic, "subject", node_by_id) if topic else None
        if topic is None or subject is None:
            raise ValidationError("The scheduled topic is missing its official syllabus hierarchy")
        return entry, plan, progress, lesson, topic, subject

    @staticmethod
    def _serialize_classroom_progress(
        progress: StudentScheduleProgress | None,
    ) -> dict[str, Any]:
        return {
            "reviewed_section_keys": list(progress.reviewed_section_keys or []) if progress else [],
            "completed_section_keys": (
                list(progress.completed_section_keys or []) if progress else []
            ),
            "bookmarked": progress.bookmarked if progress else False,
            "bookmarked_section_keys": (
                list(progress.bookmarked_section_keys or []) if progress else []
            ),
            "important_section_keys": (
                list(progress.important_section_keys or []) if progress else []
            ),
            "personal_notes": dict(progress.personal_notes or {}) if progress else {},
        }

    def _get_lesson(self, lesson_id: str) -> GeneratedLesson:
        lesson = db.session.get(GeneratedLesson, lesson_id)
        if lesson is None:
            raise NotFoundError("Generated lesson not found")
        return lesson

    def _teacher_subject_ids(self, teacher_id: str) -> list[str]:
        if db.engine.dialect.name != "postgresql":
            return []
        from app.db_models.teaching import TeacherAssignment

        today = date.today()
        return [
            str(subject_id)
            for subject_id in db.session.scalars(
                select(TeacherAssignment.subject_id).where(
                    TeacherAssignment.teacher_id == teacher_id,
                    TeacherAssignment.is_active.is_(True),
                    (TeacherAssignment.starts_on.is_(None))
                    | (TeacherAssignment.starts_on <= today),
                    (TeacherAssignment.ends_on.is_(None)) | (TeacherAssignment.ends_on >= today),
                )
            )
        ]

    def _assert_subject_access(self, actor_id: str, actor_role: str, subject_id: str) -> None:
        if actor_role == "admin":
            return
        if actor_role != "teacher" or subject_id not in self._teacher_subject_ids(actor_id):
            raise ForbiddenError("You are not assigned to this lesson subject")

    def _prepare_context(self, payload: LessonGenerationRequest) -> dict[str, Any]:
        version = db.session.get(OfficialSyllabusVersion, payload.syllabus_version_id)
        if version is None or version.status != "approved":
            raise ValidationError("Lesson generation requires an approved syllabus version")
        nodes = list(
            db.session.scalars(
                select(PublishedSyllabusNode).where(PublishedSyllabusNode.version_id == version.id)
            )
        )
        node_by_id = {str(node.id): node for node in nodes}
        topic = node_by_id.get(payload.topic_id)
        if topic is None or topic.node_type != "topic":
            raise ValidationError("The selected syllabus node is not a topic in this version")
        subject_node = _ancestor(topic, "subject", node_by_id)
        unit_node = _ancestor(topic, "unit", node_by_id)
        if subject_node is None or unit_node is None:
            raise ValidationError("The selected topic is missing its official subject or unit")
        teacher = db.session.get(AITeacherPersona, payload.teacher_persona_id)
        if (
            teacher is None
            or not teacher.is_active
            or str(teacher.subject_id) != str(subject_node.id)
        ):
            raise ValidationError("An active teacher persona for this topic subject is required")
        child_map: dict[str, list[PublishedSyllabusNode]] = {}
        for node in nodes:
            if node.parent_id:
                child_map.setdefault(str(node.parent_id), []).append(node)
        descendants: list[PublishedSyllabusNode] = []
        pending = list(child_map.get(str(topic.id), []))
        while pending:
            node = pending.pop()
            if node.node_type == "subtopic":
                descendants.append(node)
            pending.extend(child_map.get(str(node.id), []))
        descendants.sort(key=lambda item: (item.display_order, item.code))

        pages_needed = sorted(
            {int(page) for node in [topic, *descendants] for page in (node.source_pages or [])}
        )
        official_pages = list(
            db.session.scalars(
                select(OfficialNotificationPage)
                .where(
                    OfficialNotificationPage.notification_id == version.notification_id,
                    OfficialNotificationPage.page_number.in_(pages_needed or [-1]),
                )
                .order_by(OfficialNotificationPage.page_number)
            )
        )
        source_catalog: list[dict[str, Any]] = []
        allowed_references: dict[str, dict[str, Any]] = {}
        official_ref_id = f"official:{version.notification_id}"
        official_page_map = {
            str(page.page_number): (page.manual_transcription or page.raw_text).strip()
            for page in official_pages
            if (page.manual_transcription or page.raw_text or "").strip()
        }
        excerpt_by_page: dict[str, list[str]] = {}
        for node in [topic, *descendants]:
            excerpt = (node.source_excerpt or "").strip()
            if excerpt:
                for page_number in node.source_pages or []:
                    excerpt_by_page.setdefault(str(page_number), []).append(excerpt)
        for page_key, excerpts in excerpt_by_page.items():
            if not official_page_map.get(page_key):
                official_page_map[page_key] = "\n".join(dict.fromkeys(excerpts))
        if official_page_map:
            source_catalog.append(
                {
                    "id": official_ref_id,
                    "title": version.title,
                    "source_type": "official_notification",
                    "notification_number": version.notification_number,
                    "url": None,
                    "pages": official_page_map,
                }
            )
            allowed_references[official_ref_id] = {
                "pages": [int(page) for page in official_page_map]
            }
        approved_refs = list(
            db.session.scalars(
                select(ApprovedLessonReference).where(
                    ApprovedLessonReference.id.in_(payload.approved_reference_ids or [""])
                )
            )
        )
        if len(approved_refs) != len(set(payload.approved_reference_ids)):
            raise ValidationError("One or more selected reference materials were not found")
        if any(not item.is_approved for item in approved_refs):
            raise ValidationError("Only administrator-approved reference materials may be used")
        for reference in approved_refs:
            page_map = {str(page): text for page, text in (reference.pages or {}).items()}
            material = {
                "id": str(reference.id),
                "title": reference.title,
                "source_type": reference.source_type,
                "authors": reference.authors,
                "url": reference.url,
                "language_code": reference.language_code,
                "content": reference.content,
                "pages": page_map,
            }
            source_catalog.append(material)
            allowed_references[str(reference.id)] = {"pages": [int(page) for page in page_map]}
        if not source_catalog:
            raise ValidationError(
                "No approved source text is available for this topic; approve a reference first"
            )
        subtopic_data = [
            {
                "id": str(node.id),
                "title": node.title,
                "official_wording": node.official_wording,
                "source_pages": list(node.source_pages or []),
                "source_excerpt": node.source_excerpt,
            }
            for node in descendants
        ]
        teacher_data = {
            "name": teacher.name,
            "teaching_specialization": teacher.teaching_specialization,
            "teaching_methodology": teacher.teaching_methodology,
            "communication_style": teacher.communication_style,
            "teaching_depth": teacher.teaching_depth,
            "exam_preparation_expertise": teacher.exam_preparation_expertise,
            "language_capabilities": list(teacher.language_capabilities or []),
            "recommended_lesson_minutes": teacher.recommended_lesson_minutes,
        }
        return {
            "generation_inputs": {
                "syllabus_version": {
                    "id": str(version.id),
                    "version_code": version.version_code,
                    "title": version.title,
                    "notification_number": version.notification_number,
                    "notification_date": (
                        version.notification_date.isoformat() if version.notification_date else None
                    ),
                    "examination_name": version.examination_name,
                },
                "subject": {"id": str(subject_node.id), "title": subject_node.title},
                "unit": {"id": str(unit_node.id), "title": unit_node.title},
                "topic": {
                    "id": str(topic.id),
                    "title": topic.title,
                    "official_wording": topic.official_wording,
                    "source_pages": list(topic.source_pages or []),
                    "source_excerpt": topic.source_excerpt,
                },
                "subtopics": subtopic_data,
                "teacher": teacher_data,
                "references": source_catalog,
                "previous_context": payload.previous_lesson_context,
                "preferred_language": payload.language,
            },
            "subject": {"id": str(subject_node.id), "title": subject_node.title},
            "subtopic_ids": [str(node.id) for node in descendants],
            "source_catalog": source_catalog,
            "allowed_references": allowed_references,
        }

    def _fingerprint(self, payload: LessonGenerationRequest, prepared: dict[str, Any]) -> str:
        encoded = json.dumps(
            {
                "prompt_version": PROMPT_VERSION,
                "model": self.settings.groq_lesson_model,
                "request": payload.model_dump(mode="json"),
                "generation_inputs": prepared["generation_inputs"],
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int) -> float | None:
        input_rate = self.settings.groq_input_cost_per_million_usd
        output_rate = self.settings.groq_output_cost_per_million_usd
        if input_rate is None or output_rate is None:
            return None
        return (prompt_tokens * input_rate + completion_tokens * output_rate) / 1_000_000


__all__ = ["LessonGenerationService"]
