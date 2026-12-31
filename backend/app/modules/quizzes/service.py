"""Question-bank review, assessment delivery, and server-side scoring services."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.common.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.admin.models import AdminAuditLog, ContentWorkflowEvent, PortalSetting
from app.modules.lessons.models import ApprovedLessonReference
from app.modules.official_syllabus.models import (
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    new_uuid,
)
from app.modules.quizzes.engine import (
    grade_responses,
    question_count_for_topics,
    select_balanced_questions,
)
from app.modules.quizzes.generation import GroqQuestionGenerator
from app.modules.quizzes.models import (
    AssessmentAttempt,
    AssessmentAttemptItem,
    AssessmentDefinition,
    AssessmentQuestionVersion,
)
from app.modules.quizzes.schemas import (
    AssessmentDefinitionCreate,
    AssessmentReviewRequest,
    AttemptAnswerBatch,
    AttemptStartRequest,
    QuestionDraft,
    QuestionGenerationOutput,
    QuestionGenerationRequest,
    QuestionReviewRequest,
)
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
)


class QuestionGenerator(Protocol):
    def generate(
        self,
        request: QuestionGenerationRequest,
        *,
        topic: dict[str, str],
        references: list[dict[str, Any]],
    ) -> QuestionGenerationOutput: ...


def _as_iso(value: datetime | None) -> str | None:
    return _as_utc(value).isoformat() if value else None


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _option_text(snapshot: dict[str, Any], option_id: str | None, language: str) -> str | None:
    if option_id is None:
        return None
    for option in snapshot["options"]:
        if option["option_id"] == option_id:
            return option[f"text_{language}"]
    return None


class AssessmentService:
    def __init__(
        self,
        settings: Settings,
        generator: QuestionGenerator | None = None,
    ) -> None:
        self.settings = settings
        self._question_generator = generator

    def list_questions(
        self,
        *,
        syllabus_version_id: str | None,
        verification_status: str | None,
        limit: int = 100,
    ) -> dict[str, Any]:
        statement = select(AssessmentQuestionVersion)
        if syllabus_version_id:
            statement = statement.where(
                AssessmentQuestionVersion.syllabus_version_id == syllabus_version_id
            )
        if verification_status:
            statement = statement.where(
                AssessmentQuestionVersion.verification_status == verification_status
            )
        rows = list(
            db.session.scalars(
                statement.order_by(
                    AssessmentQuestionVersion.created_at.desc(),
                    AssessmentQuestionVersion.version_number.desc(),
                ).limit(limit)
            )
        )
        return {"questions": [self._serialize_question_admin(row) for row in rows]}

    def create_question(
        self,
        draft: QuestionDraft,
        created_by: str,
        *,
        is_ai_generated: bool = False,
    ) -> dict[str, Any]:
        nodes = self._validate_question_scope(draft)
        return self._insert_question_version(
            draft,
            created_by,
            nodes=nodes,
            is_ai_generated=is_ai_generated,
            stable_id=None,
            version_number=1,
            prior_version_id=None,
        )

    def create_teacher_question(
        self, draft: QuestionDraft, created_by: str
    ) -> dict[str, Any]:
        from app.modules.admin.service import AdminPortalService

        setting = db.session.get(PortalSetting, "teacher_quiz_submission_enabled")
        if setting is not None and setting.value is False:
            raise ConflictError("Teacher quiz submission is disabled by an administrator")
        nodes = self._validate_question_scope(draft)
        AdminPortalService(self.settings).assert_teacher_topic_access(
            created_by,
            syllabus_version_id=draft.syllabus_version_id,
            topic_id=draft.topic_node_id,
            subject_id=str(nodes["subject"].id),
        )
        result = self._insert_question_version(
            draft,
            created_by,
            nodes=nodes,
            is_ai_generated=False,
            stable_id=None,
            version_number=1,
            prior_version_id=None,
            commit=False,
        )
        question = db.session.scalar(
            select(AssessmentQuestionVersion).where(
                AssessmentQuestionVersion.stable_id == result["id"],
                AssessmentQuestionVersion.is_current.is_(True),
            )
        )
        if question is None:
            raise ConflictError("Teacher question draft could not be loaded after creation")
        question.verification_status = "pending_review"
        db.session.add(
            ContentWorkflowEvent(
                entity_type="question",
                entity_id=str(question.stable_id),
                from_state="DRAFT",
                to_state="UNDER_REVIEW",
                actor_id=created_by,
            )
        )
        db.session.add(
            AdminAuditLog(
                actor_id=created_by,
                action="question.submitted",
                entity_type="question",
                entity_id=str(question.stable_id),
                old_values={"verification_status": "draft"},
                new_values={"verification_status": "pending_review"},
            )
        )
        db.session.commit()
        return self._serialize_question_admin(question)

    def list_teacher_questions(self, actor_id: str, *, limit: int = 100) -> dict[str, Any]:
        questions = db.session.scalars(
            select(AssessmentQuestionVersion)
            .where(
                AssessmentQuestionVersion.created_by == actor_id,
                AssessmentQuestionVersion.is_current.is_(True),
            )
            .order_by(AssessmentQuestionVersion.created_at.desc())
            .limit(limit)
        )
        return {"questions": [self._serialize_question_admin(row) for row in questions]}

    def list_teacher_assessments(self, actor_id: str) -> dict[str, Any]:
        assessments = db.session.scalars(
            select(AssessmentDefinition)
            .where(AssessmentDefinition.created_by == actor_id)
            .order_by(AssessmentDefinition.updated_at.desc())
        )
        return {
            "assessments": [self._serialize_assessment(item) for item in assessments]
        }

    def update_question(
        self, stable_id: str, draft: QuestionDraft, created_by: str
    ) -> dict[str, Any]:
        current = db.session.scalar(
            select(AssessmentQuestionVersion)
            .where(
                AssessmentQuestionVersion.stable_id == stable_id,
                AssessmentQuestionVersion.is_current.is_(True),
            )
            .with_for_update()
        )
        if current is None:
            raise NotFoundError("Question not found")
        if current.syllabus_version_id != draft.syllabus_version_id:
            raise ValidationError("A question version cannot change its syllabus version")
        nodes = self._validate_question_scope(draft)
        current.is_current = False
        row = self._insert_question_version(
            draft,
            created_by,
            nodes=nodes,
            is_ai_generated=False,
            stable_id=str(current.stable_id),
            version_number=current.version_number + 1,
            prior_version_id=str(current.id),
            commit=False,
        )
        db.session.commit()
        return row

    def review_question(
        self,
        stable_id: str,
        payload: QuestionReviewRequest,
        reviewer_id: str,
    ) -> dict[str, Any]:
        question = db.session.scalar(
            select(AssessmentQuestionVersion)
            .where(
                AssessmentQuestionVersion.stable_id == stable_id,
                AssessmentQuestionVersion.is_current.is_(True),
            )
            .with_for_update()
        )
        if question is None:
            raise NotFoundError("Question not found")
        if question.verification_status not in {"draft", "pending_review", "rejected"}:
            raise ConflictError("Only an unverified current question can be reviewed")
        previous_status = question.verification_status
        question.verification_status = "verified" if payload.verified else "rejected"
        question.reviewer_note = payload.reviewer_note
        question.reviewed_by = reviewer_id
        question.reviewed_at = datetime.now(UTC)
        target_state = "APPROVED" if payload.verified else "NEEDS_REVISION"
        db.session.add(
            ContentWorkflowEvent(
                entity_type="question",
                entity_id=str(question.stable_id),
                from_state="UNDER_REVIEW",
                to_state=target_state,
                actor_id=reviewer_id,
                comments=payload.reviewer_note,
            )
        )
        db.session.add(
            AdminAuditLog(
                actor_id=reviewer_id,
                action=f"question.{target_state.lower()}",
                entity_type="question",
                entity_id=str(question.stable_id),
                old_values={"verification_status": previous_status},
                new_values={
                    "verification_status": question.verification_status,
                    "reviewer_note": payload.reviewer_note,
                },
            )
        )
        db.session.commit()
        return self._serialize_question_admin(question)

    def generate_question(
        self,
        payload: QuestionGenerationRequest,
        created_by: str,
    ) -> dict[str, Any]:
        nodes = self._validate_question_scope(payload)
        references = list(
            db.session.scalars(
                select(ApprovedLessonReference).where(
                    ApprovedLessonReference.id.in_(payload.approved_reference_ids),
                    ApprovedLessonReference.is_approved.is_(True),
                )
            )
        )
        if len(references) != len(payload.approved_reference_ids):
            raise ValidationError("Only administrator-approved source materials can be used")
        topic = nodes["topic"]
        source_data = [
            {
                "id": str(reference.id),
                "title": reference.title,
                "url": reference.url,
                "language_code": reference.language_code,
                "pages": reference.pages or {},
                "content": reference.content,
            }
            for reference in references
        ]
        generated = self._generator().generate(
            payload,
            topic={"title": topic.title, "official_wording": topic.official_wording},
            references=source_data,
        )
        pages = sorted(
            {
                int(page)
                for reference in references
                for page in (reference.pages or {})
                if str(page).isdigit() and int(page) > 0
            }
        )
        draft = QuestionDraft(
            syllabus_version_id=payload.syllabus_version_id,
            stage_node_id=payload.stage_node_id,
            paper_node_id=payload.paper_node_id,
            subject_node_id=payload.subject_node_id,
            unit_node_id=payload.unit_node_id,
            topic_node_id=payload.topic_node_id,
            question_type=payload.question_type,
            difficulty=payload.difficulty,
            prompt_en=generated.prompt_en,
            prompt_te=generated.prompt_te,
            options=generated.options,
            correct_option_id=generated.correct_option_id,
            explanation_en=generated.explanation_en,
            explanation_te=generated.explanation_te,
            option_explanations_en=generated.option_explanations_en,
            option_explanations_te=generated.option_explanations_te,
            source_title="; ".join(reference.title for reference in references),
            source_reference_ids=[str(reference.id) for reference in references],
            source_url=references[0].url if len(references) == 1 else None,
            source_pages=pages,
            source_excerpt="\n\n".join(
                f"{reference.title}\n{reference.content[:1500]}" for reference in references
            )[:6000],
        )
        return self.create_question(draft, created_by, is_ai_generated=True)

    def list_assessments(self, *, admin: bool) -> dict[str, Any]:
        statement = select(AssessmentDefinition)
        if not admin:
            active = self._active_syllabus_version()
            if active is None:
                return {"assessments": []}
            statement = statement.where(
                AssessmentDefinition.status == "published",
                AssessmentDefinition.syllabus_version_id == active.id,
            )
        rows = list(db.session.scalars(statement.order_by(AssessmentDefinition.updated_at.desc())))
        return {"assessments": [self._serialize_assessment(row) for row in rows]}

    def create_assessment(
        self, payload: AssessmentDefinitionCreate, created_by: str
    ) -> dict[str, Any]:
        self._require_active_version(payload.syllabus_version_id)
        self._validate_assessment_scope(payload)
        row = AssessmentDefinition(
            syllabus_version_id=payload.syllabus_version_id,
            kind=payload.kind,
            title=payload.title,
            title_te=payload.title_te,
            stage_node_id=payload.stage_node_id,
            paper_node_id=payload.paper_node_id,
            subject_node_id=payload.subject_node_id,
            unit_node_id=payload.unit_node_id,
            topic_node_id=payload.topic_node_id,
            question_count=payload.question_count,
            question_bands=[band.model_dump() for band in payload.question_bands],
            duration_minutes=payload.duration_minutes,
            marks_per_question=Decimal(str(payload.marks_per_question)),
            negative_marking_numerator=payload.negative_marking_numerator,
            negative_marking_denominator=payload.negative_marking_denominator,
            difficulty_distribution=payload.difficulty_distribution,
            question_types=payload.question_types,
            max_attempts=payload.max_attempts,
            created_by=created_by,
        )
        db.session.add(row)
        db.session.add(
            AdminAuditLog(
                actor_id=created_by,
                action="assessment.draft_created",
                entity_type="assessment",
                entity_id=str(row.id),
                new_values={"workflow_state": "DRAFT", "kind": row.kind},
            )
        )
        db.session.commit()
        return self._serialize_assessment(row)

    def submit_assessment(self, assessment_id: str, actor_id: str) -> dict[str, Any]:
        assessment = db.session.scalar(
            select(AssessmentDefinition)
            .where(AssessmentDefinition.id == assessment_id)
            .with_for_update()
        )
        if assessment is None:
            raise NotFoundError("Assessment not found")
        if str(assessment.created_by) != actor_id:
            raise ForbiddenError("Only the assessment author can submit it")
        if assessment.workflow_state not in {"DRAFT", "NEEDS_REVISION"}:
            raise ConflictError("Only a draft or revised assessment can be submitted")
        previous_state = assessment.workflow_state
        assessment.workflow_state = "UNDER_REVIEW"
        assessment.review_note = None
        db.session.add(
            ContentWorkflowEvent(
                entity_type="assessment",
                entity_id=str(assessment.id),
                from_state=previous_state,
                to_state="UNDER_REVIEW",
                actor_id=actor_id,
            )
        )
        db.session.add(
            AdminAuditLog(
                actor_id=actor_id,
                action="assessment.submitted",
                entity_type="assessment",
                entity_id=str(assessment.id),
                old_values={"workflow_state": previous_state},
                new_values={"workflow_state": "UNDER_REVIEW"},
            )
        )
        db.session.commit()
        return self._serialize_assessment(assessment)

    def create_teacher_assessment(
        self, payload: AssessmentDefinitionCreate, actor_id: str
    ) -> dict[str, Any]:
        from app.modules.admin.service import AdminPortalService

        setting = db.session.get(PortalSetting, "teacher_quiz_submission_enabled")
        if setting is not None and setting.value is False:
            raise ConflictError("Teacher quiz submission is disabled by an administrator")
        if (
            payload.kind != "topic"
            or payload.topic_node_id is None
            or payload.subject_node_id is None
        ):
            raise ValidationError(
                "Teacher-created assessments must be topic quizzes in an assigned subject"
            )
        AdminPortalService(self.settings).assert_teacher_topic_access(
            actor_id,
            syllabus_version_id=payload.syllabus_version_id,
            topic_id=payload.topic_node_id,
            subject_id=payload.subject_node_id,
        )
        return self.create_assessment(payload, actor_id)

    def review_assessment(
        self,
        assessment_id: str,
        payload: AssessmentReviewRequest,
        reviewer_id: str,
    ) -> dict[str, Any]:
        assessment = db.session.scalar(
            select(AssessmentDefinition)
            .where(AssessmentDefinition.id == assessment_id)
            .with_for_update()
        )
        if assessment is None:
            raise NotFoundError("Assessment not found")
        if assessment.workflow_state != "UNDER_REVIEW":
            raise ConflictError("Only a submitted assessment can be reviewed")
        previous_state = assessment.workflow_state
        target_state = "APPROVED" if payload.approved else "NEEDS_REVISION"
        assessment.workflow_state = target_state
        assessment.review_note = payload.reviewer_note
        db.session.add(
            ContentWorkflowEvent(
                entity_type="assessment",
                entity_id=str(assessment.id),
                from_state=previous_state,
                to_state=target_state,
                actor_id=reviewer_id,
                comments=payload.reviewer_note,
            )
        )
        db.session.add(
            AdminAuditLog(
                actor_id=reviewer_id,
                action=f"assessment.{target_state.lower()}",
                entity_type="assessment",
                entity_id=str(assessment.id),
                old_values={"workflow_state": previous_state},
                new_values={
                    "workflow_state": target_state,
                    "reviewer_note": payload.reviewer_note,
                },
            )
        )
        db.session.commit()
        return self._serialize_assessment(assessment)

    def publish_assessment(self, assessment_id: str, published_by: str) -> dict[str, Any]:
        assessment = db.session.scalar(
            select(AssessmentDefinition)
            .where(AssessmentDefinition.id == assessment_id)
            .with_for_update()
        )
        if assessment is None:
            raise NotFoundError("Assessment not found")
        if assessment.status != "draft" or assessment.workflow_state != "APPROVED":
            raise ConflictError("Only an explicitly approved assessment can be published")
        active = self._active_syllabus_version()
        if active is None or str(active.id) != str(assessment.syllabus_version_id):
            raise ConflictError("Assessment must use the active approved syllabus version")
        candidates = self._candidate_questions(assessment)
        if not candidates:
            raise ConflictError("No verified questions match this assessment")
        if assessment.kind != "cumulative" and len(candidates) < assessment.question_count:
            raise ConflictError(
                "Not enough distinct verified questions to publish this assessment",
                details={"required": assessment.question_count, "available": len(candidates)},
            )
        assessment.status = "published"
        assessment.published_by = published_by
        assessment.published_at = datetime.now(UTC)
        assessment.workflow_state = "PUBLISHED"
        db.session.add(
            ContentWorkflowEvent(
                entity_type="assessment",
                entity_id=str(assessment.id),
                from_state="APPROVED",
                to_state="PUBLISHED",
                actor_id=published_by,
            )
        )
        db.session.add(
            AdminAuditLog(
                actor_id=published_by,
                action="assessment.published",
                entity_type="assessment",
                entity_id=str(assessment.id),
                old_values={"workflow_state": "APPROVED"},
                new_values={"workflow_state": "PUBLISHED"},
            )
        )
        db.session.commit()
        return self._serialize_assessment(assessment)

    def start_attempt(
        self,
        profile_id: str,
        assessment_id: str,
        payload: AttemptStartRequest,
    ) -> dict[str, Any]:
        existing = db.session.scalar(
            select(AssessmentAttempt).where(
                AssessmentAttempt.profile_id == profile_id,
                AssessmentAttempt.idempotency_key == payload.idempotency_key,
            )
        )
        if existing:
            if str(existing.assessment_id) != assessment_id:
                raise ConflictError("Idempotency key was already used for a different assessment")
            return self.get_attempt(profile_id, str(existing.id))

        assessment = db.session.scalar(
            select(AssessmentDefinition)
            .where(AssessmentDefinition.id == assessment_id)
            .with_for_update()
        )
        if assessment is None or assessment.status != "published":
            raise NotFoundError("Published assessment not found")
        self._require_active_version(str(assessment.syllabus_version_id))

        active_attempts = list(
            db.session.scalars(
                select(AssessmentAttempt)
                .where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.assessment_id == assessment.id,
                    AssessmentAttempt.status == "in_progress",
                )
                .with_for_update()
            )
        )
        for active_attempt in active_attempts:
            if _as_utc(active_attempt.expires_at) <= datetime.now(UTC):
                self._finalize_attempt(active_attempt, expired=True)
                db.session.commit()
            else:
                return self._serialize_attempt(active_attempt)

        attempt_number = (
            db.session.scalar(
                select(func.count(AssessmentAttempt.id)).where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.assessment_id == assessment.id,
                )
            )
            or 0
        ) + 1
        if assessment.max_attempts and attempt_number > assessment.max_attempts:
            raise ForbiddenError("The maximum number of attempts for this assessment was reached")

        completed_topics = self._completed_topic_ids(
            profile_id, str(assessment.syllabus_version_id)
        )
        question_count = (
            question_count_for_topics(len(completed_topics), assessment.question_bands or [])
            if assessment.kind == "cumulative"
            else assessment.question_count
        )
        if question_count < 1:
            raise ConflictError("Complete at least one scheduled topic before a cumulative quiz")
        candidates = self._candidate_questions(
            assessment,
            completed_topics=completed_topics if assessment.kind == "cumulative" else None,
        )
        recent_ids = self._recent_question_ids(profile_id, str(assessment.id))
        selected = select_balanced_questions(
            candidates,
            question_count=question_count,
            difficulty_distribution=assessment.difficulty_distribution,
            recently_used_ids=recent_ids,
        )
        if len(selected) != question_count:
            raise ConflictError(
                "The reviewed question bank cannot fill this assessment without duplicate items",
                details={
                    "required": question_count,
                    "available": len(candidates),
                    "selected": len(selected),
                },
            )

        now = datetime.now(UTC)
        maximum_score = Decimal(str(assessment.marks_per_question)) * question_count
        definition_snapshot = self._definition_snapshot(assessment, question_count)
        attempt = AssessmentAttempt(
            assessment_id=str(assessment.id),
            profile_id=profile_id,
            idempotency_key=payload.idempotency_key,
            attempt_number=attempt_number,
            syllabus_version_id=str(assessment.syllabus_version_id),
            definition_snapshot=definition_snapshot,
            started_at=now,
            expires_at=now + timedelta(minutes=assessment.duration_minutes),
            maximum_score=maximum_score,
        )
        db.session.add(attempt)
        db.session.flush()
        for position, (question, was_repeated) in enumerate(selected, start=1):
            db.session.add(
                AssessmentAttemptItem(
                    attempt_id=str(attempt.id),
                    question_version_id=str(question.id),
                    stable_question_id=str(question.stable_id),
                    position=position,
                    question_snapshot=self._question_snapshot(question, was_repeated=was_repeated),
                )
            )
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            duplicate = db.session.scalar(
                select(AssessmentAttempt).where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.idempotency_key == payload.idempotency_key,
                )
            )
            if duplicate is None:
                raise
            return self.get_attempt(profile_id, str(duplicate.id))
        return self._serialize_attempt(attempt)

    def get_attempt(self, profile_id: str, attempt_id: str) -> dict[str, Any]:
        attempt = self._owned_attempt(profile_id, attempt_id)
        if attempt.status == "in_progress" and _as_utc(attempt.expires_at) <= datetime.now(UTC):
            self._finalize_attempt(attempt, expired=True)
            db.session.commit()
        return self._serialize_attempt(attempt)

    def save_answers(
        self,
        profile_id: str,
        attempt_id: str,
        payload: AttemptAnswerBatch,
    ) -> dict[str, Any]:
        attempt = self._owned_attempt(profile_id, attempt_id, lock=True)
        if attempt.status != "in_progress":
            raise ConflictError("Submitted assessment responses cannot be changed")
        if _as_utc(attempt.expires_at) <= datetime.now(UTC):
            self._finalize_attempt(attempt, expired=True)
            db.session.commit()
            return self._serialize_attempt(attempt)
        rows = {
            str(item.id): item
            for item in db.session.scalars(
                select(AssessmentAttemptItem).where(AssessmentAttemptItem.attempt_id == attempt.id)
            )
        }
        unknown = sorted(
            answer.question_id for answer in payload.answers if answer.question_id not in rows
        )
        if unknown:
            raise ValidationError(
                "Responses include questions outside this attempt",
                details={"unknown_question_ids": unknown},
            )
        now = datetime.now(UTC)
        for answer in payload.answers:
            item = rows[answer.question_id]
            item.selected_option_id = answer.selected_option_id
            item.is_marked_for_review = answer.is_marked_for_review
            item.answered_at = now if answer.selected_option_id else None
        db.session.commit()
        return self._serialize_attempt(attempt)

    def submit_attempt(
        self,
        profile_id: str,
        attempt_id: str,
        submission_key: str,
    ) -> dict[str, Any]:
        attempt = self._owned_attempt(profile_id, attempt_id, lock=True)
        if attempt.status != "in_progress":
            return self._serialize_attempt(attempt)
        attempt.submission_key = submission_key
        self._finalize_attempt(attempt, expired=_as_utc(attempt.expires_at) <= datetime.now(UTC))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            duplicate = db.session.scalar(
                select(AssessmentAttempt).where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.submission_key == submission_key,
                )
            )
            if duplicate is None or str(duplicate.id) != attempt_id:
                raise ConflictError("Submission key was already used for another attempt") from None
            return self._serialize_attempt(duplicate)
        return self._serialize_attempt(attempt)

    def list_attempts(self, profile_id: str, *, limit: int = 50) -> dict[str, Any]:
        rows = list(
            db.session.scalars(
                select(AssessmentAttempt)
                .where(AssessmentAttempt.profile_id == profile_id)
                .order_by(AssessmentAttempt.created_at.desc())
                .limit(limit)
            )
        )
        return {"attempts": [self._serialize_attempt(row, include_questions=False) for row in rows]}

    def analytics(self, profile_id: str) -> dict[str, Any]:
        attempts = list(
            db.session.scalars(
                select(AssessmentAttempt)
                .where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.status.in_(("submitted", "expired")),
                )
                .order_by(AssessmentAttempt.submitted_at.asc())
            )
        )
        topic_totals: dict[str, dict[str, Any]] = {}
        subject_totals: dict[str, dict[str, Any]] = {}
        mistakes: Counter[str] = Counter()
        timeline: list[dict[str, Any]] = []
        for attempt in attempts:
            result = attempt.result_snapshot or {}
            for row in result.get("topic_performance", []):
                topic = topic_totals.setdefault(
                    row["topic_id"],
                    {
                        "topic_id": row["topic_id"],
                        "topic_title": row["topic_title"],
                        "total": 0,
                        "correct": 0,
                    },
                )
                topic["total"] += row["total"]
                topic["correct"] += row["correct"]
            for question in result.get("review", []):
                subject_info = question["topic"]
                subject_id = subject_info["subject_id"]
                subject = subject_totals.setdefault(
                    subject_id,
                    {
                        "subject_id": subject_id,
                        "subject_title": subject_info["subject_title"],
                        "total": 0,
                        "correct": 0,
                    },
                )
                subject["total"] += 1
                subject["correct"] += int(question["is_correct"])
                if question["selected_option_id"] is not None and not question["is_correct"]:
                    mistakes[question["question_id"]] += 1
            timeline.append(
                {
                    "attempt_id": str(attempt.id),
                    "assessment_title": attempt.definition_snapshot["title"],
                    "submitted_at": _as_iso(attempt.submitted_at),
                    "score": float(attempt.score or 0),
                    "maximum_score": float(attempt.maximum_score),
                    "accuracy": result.get("accuracy", 0),
                }
            )
        for row in (*topic_totals.values(), *subject_totals.values()):
            row["accuracy"] = round(100 * row["correct"] / row["total"], 2) if row["total"] else 0.0
        return {
            "attempt_count": len(attempts),
            "topic_performance": sorted(
                topic_totals.values(), key=lambda row: (row["accuracy"], row["topic_title"])
            ),
            "subject_performance": sorted(
                subject_totals.values(), key=lambda row: (row["accuracy"], row["subject_title"])
            ),
            "frequent_mistakes": [
                {"question_id": question_id, "incorrect_attempts": count}
                for question_id, count in mistakes.most_common(10)
            ],
            "improvement_over_time": timeline,
        }

    def _generator(self) -> QuestionGenerator:
        if self._question_generator is None:
            self._question_generator = GroqQuestionGenerator(self.settings)
        return self._question_generator

    def _active_syllabus_version(self) -> OfficialSyllabusVersion | None:
        return db.session.scalar(
            select(OfficialSyllabusVersion).where(
                OfficialSyllabusVersion.is_current.is_(True),
                OfficialSyllabusVersion.status == "approved",
            )
        )

    def _require_active_version(self, version_id: str) -> OfficialSyllabusVersion:
        version = self._active_syllabus_version()
        if version is None or str(version.id) != version_id:
            raise ConflictError("Assessment must use the active approved syllabus version")
        return version

    def _validate_question_scope(self, draft: QuestionDraft) -> dict[str, PublishedSyllabusNode]:
        self._require_active_version(draft.syllabus_version_id)
        ids = {
            "subject": draft.subject_node_id,
            "unit": draft.unit_node_id,
            "topic": draft.topic_node_id,
        }
        if draft.stage_node_id:
            ids["stage"] = draft.stage_node_id
        if draft.paper_node_id:
            ids["paper"] = draft.paper_node_id
        nodes: dict[str, PublishedSyllabusNode] = {}
        for expected_type, node_id in ids.items():
            node = db.session.scalar(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.id == node_id,
                    PublishedSyllabusNode.version_id == draft.syllabus_version_id,
                    PublishedSyllabusNode.node_type == expected_type,
                )
            )
            if node is None:
                raise ValidationError(
                    "Question scope must reference nodes from the selected syllabus version",
                    details={"node_type": expected_type, "node_id": node_id},
                )
            nodes[expected_type] = node
        if str(nodes["unit"].parent_id) != str(nodes["subject"].id):
            raise ValidationError("The selected unit does not belong to the selected subject")
        if str(nodes["topic"].parent_id) != str(nodes["unit"].id):
            raise ValidationError("The selected topic does not belong to the selected unit")
        parent_id = nodes["subject"].parent_id
        if parent_id:
            parent = db.session.get(PublishedSyllabusNode, parent_id)
            if parent and parent.version_id == draft.syllabus_version_id:
                if parent.node_type == "paper":
                    nodes.setdefault("paper", parent)
                    stage = db.session.get(PublishedSyllabusNode, parent.parent_id)
                    if stage and stage.node_type == "stage":
                        nodes.setdefault("stage", stage)
                elif parent.node_type == "stage":
                    nodes.setdefault("stage", parent)
        if "paper" in nodes and str(parent_id) != str(nodes["paper"].id):
            raise ValidationError("The selected subject does not belong to the selected paper")
        if "stage" in nodes:
            ancestor_id = nodes["paper"].parent_id if "paper" in nodes else parent_id
            if ancestor_id and str(ancestor_id) != str(nodes["stage"].id):
                raise ValidationError("The selected paper does not belong to the selected stage")
        return nodes

    def _validate_assessment_scope(self, payload: AssessmentDefinitionCreate) -> None:
        expected = {
            "topic": ("topic_node_id", "topic"),
            "unit": ("unit_node_id", "unit"),
            "subject": ("subject_node_id", "subject"),
            "screening": ("stage_node_id", "stage"),
            "mains_paper_i": ("paper_node_id", "paper"),
            "mains_paper_ii": ("paper_node_id", "paper"),
        }
        node: PublishedSyllabusNode | None = None
        if payload.kind in expected:
            attr, node_type = expected[payload.kind]
            node_id = getattr(payload, attr)
            if not node_id:
                raise ValidationError(f"{payload.kind} assessments require a {node_type} scope")
            node = db.session.scalar(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.id == node_id,
                    PublishedSyllabusNode.version_id == payload.syllabus_version_id,
                    PublishedSyllabusNode.node_type == node_type,
                )
            )
            if node is None:
                raise ValidationError(f"Assessment {node_type} must belong to its syllabus version")
        if payload.kind == "cumulative" and any(
            (
                payload.stage_node_id,
                payload.paper_node_id,
                payload.subject_node_id,
                payload.unit_node_id,
                payload.topic_node_id,
            )
        ):
            raise ValidationError(
                "Cumulative assessments cannot be restricted to one syllabus node"
            )
        if payload.kind in {"mains_paper_i", "mains_paper_ii"} and node:
            parent = db.session.get(PublishedSyllabusNode, node.parent_id)
            if parent is None or parent.node_type != "stage":
                raise ValidationError("Mains paper must belong to a stage in the selected syllabus")
        if payload.kind == "topic":
            topic = db.session.get(PublishedSyllabusNode, payload.topic_node_id)
            if topic is None or topic.parent_id is None:
                raise ValidationError("Topic quiz must use an active topic node")

    def _insert_question_version(
        self,
        draft: QuestionDraft,
        created_by: str,
        *,
        nodes: dict[str, PublishedSyllabusNode],
        is_ai_generated: bool,
        stable_id: str | None,
        version_number: int,
        prior_version_id: str | None,
        commit: bool = True,
    ) -> dict[str, Any]:
        row = AssessmentQuestionVersion(
            stable_id=stable_id or new_uuid(),
            version_number=version_number,
            prior_version_id=prior_version_id,
            syllabus_version_id=draft.syllabus_version_id,
            stage_node_id=str(nodes["stage"].id) if "stage" in nodes else None,
            paper_node_id=str(nodes["paper"].id) if "paper" in nodes else None,
            subject_node_id=str(nodes["subject"].id),
            unit_node_id=str(nodes["unit"].id),
            topic_node_id=str(nodes["topic"].id),
            question_type=draft.question_type,
            difficulty=draft.difficulty,
            content={
                "prompt_en": draft.prompt_en,
                "prompt_te": draft.prompt_te,
                "options": [option.model_dump() for option in draft.options],
            },
            answer_key={"correct_option_id": draft.correct_option_id},
            explanations={
                "en": draft.explanation_en,
                "te": draft.explanation_te,
                "options_en": draft.option_explanations_en,
                "options_te": draft.option_explanations_te,
            },
            source={
                "title": draft.source_title,
                "reference_ids": draft.source_reference_ids,
                "url": draft.source_url,
                "pages": draft.source_pages,
                "excerpt": draft.source_excerpt,
            },
            is_ai_generated=is_ai_generated,
            verification_status="pending_review" if is_ai_generated else "draft",
            created_by=created_by,
            is_current=True,
        )
        db.session.add(row)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return self._serialize_question_admin(row)

    def _serialize_question_admin(self, question: AssessmentQuestionVersion) -> dict[str, Any]:
        topic = db.session.get(PublishedSyllabusNode, question.topic_node_id)
        return {
            "id": str(question.stable_id),
            "version_id": str(question.id),
            "version_number": question.version_number,
            "prior_version_id": str(question.prior_version_id)
            if question.prior_version_id
            else None,
            "syllabus_version_id": str(question.syllabus_version_id),
            "stage_node_id": str(question.stage_node_id) if question.stage_node_id else None,
            "paper_node_id": str(question.paper_node_id) if question.paper_node_id else None,
            "subject_node_id": str(question.subject_node_id),
            "unit_node_id": str(question.unit_node_id),
            "topic_node_id": str(question.topic_node_id),
            "topic_title": topic.title if topic else "",
            "question_type": question.question_type,
            "difficulty": question.difficulty,
            **(question.content or {}),
            **(question.answer_key or {}),
            "explanations": question.explanations,
            "source": question.source,
            "is_ai_generated": question.is_ai_generated,
            "verification_status": question.verification_status,
            "reviewer_note": question.reviewer_note,
            "created_at": _as_iso(question.created_at),
            "reviewed_at": _as_iso(question.reviewed_at),
        }

    def _serialize_assessment(self, assessment: AssessmentDefinition) -> dict[str, Any]:
        return {
            "id": str(assessment.id),
            "syllabus_version_id": str(assessment.syllabus_version_id),
            "kind": assessment.kind,
            "title": assessment.title,
            "title_te": assessment.title_te,
            "stage_node_id": str(assessment.stage_node_id) if assessment.stage_node_id else None,
            "paper_node_id": str(assessment.paper_node_id) if assessment.paper_node_id else None,
            "subject_node_id": str(assessment.subject_node_id)
            if assessment.subject_node_id
            else None,
            "unit_node_id": str(assessment.unit_node_id) if assessment.unit_node_id else None,
            "topic_node_id": str(assessment.topic_node_id) if assessment.topic_node_id else None,
            "question_count": assessment.question_count,
            "question_bands": assessment.question_bands,
            "duration_minutes": assessment.duration_minutes,
            "marks_per_question": float(assessment.marks_per_question),
            "negative_marking_numerator": assessment.negative_marking_numerator,
            "negative_marking_denominator": assessment.negative_marking_denominator,
            "difficulty_distribution": assessment.difficulty_distribution,
            "question_types": assessment.question_types,
            "max_attempts": assessment.max_attempts,
            "status": assessment.status,
            "workflow_state": assessment.workflow_state,
            "created_by": str(assessment.created_by),
            "review_note": assessment.review_note,
            "published_at": _as_iso(assessment.published_at),
        }

    def _candidate_questions(
        self,
        assessment: AssessmentDefinition,
        *,
        completed_topics: set[str] | None = None,
    ) -> list[AssessmentQuestionVersion]:
        statement = select(AssessmentQuestionVersion).where(
            AssessmentQuestionVersion.syllabus_version_id == assessment.syllabus_version_id,
            AssessmentQuestionVersion.is_current.is_(True),
            AssessmentQuestionVersion.verification_status == "verified",
            AssessmentQuestionVersion.question_type.in_(
                assessment.question_types or ["single_choice"]
            ),
        )
        for field in (
            "stage_node_id",
            "paper_node_id",
            "subject_node_id",
            "unit_node_id",
            "topic_node_id",
        ):
            node_id = getattr(assessment, field)
            if node_id:
                statement = statement.where(getattr(AssessmentQuestionVersion, field) == node_id)
        if assessment.kind in {"mains_paper_i", "mains_paper_ii"} and assessment.paper_node_id:
            paper = db.session.get(PublishedSyllabusNode, assessment.paper_node_id)
            if paper and paper.parent_id:
                statement = statement.where(
                    AssessmentQuestionVersion.stage_node_id == paper.parent_id
                )
        rows = list(
            db.session.scalars(
                statement.order_by(
                    AssessmentQuestionVersion.topic_node_id,
                    AssessmentQuestionVersion.difficulty,
                    AssessmentQuestionVersion.stable_id,
                )
            )
        )
        if completed_topics is not None:
            rows = [row for row in rows if str(row.topic_node_id) in completed_topics]
        return rows

    def _completed_topic_ids(self, profile_id: str, syllabus_version_id: str) -> set[str]:
        statement = (
            select(ScheduledClass.syllabus_topic_id)
            .join(
                StudentScheduleProgress,
                StudentScheduleProgress.schedule_entry_id == ScheduledClass.id,
            )
            .join(SyllabusSchedulePlan, SyllabusSchedulePlan.id == ScheduledClass.schedule_plan_id)
            .join(
                OfficialSyllabusVersion,
                OfficialSyllabusVersion.id == SyllabusSchedulePlan.syllabus_version_id,
            )
            .where(
                StudentScheduleProgress.profile_id == profile_id,
                StudentScheduleProgress.completion_confirmed.is_(True),
                StudentScheduleProgress.status == "completed",
                ScheduledClass.activity_type == "topic",
                ScheduledClass.syllabus_topic_id.is_not(None),
                ScheduledClass.scheduled_date <= date.today(),
                SyllabusSchedulePlan.syllabus_version_id == syllabus_version_id,
                SyllabusSchedulePlan.is_current.is_(True),
                SyllabusSchedulePlan.status == "published",
                OfficialSyllabusVersion.is_current.is_(True),
                OfficialSyllabusVersion.status == "approved",
            )
        )
        return {str(topic_id) for topic_id in db.session.scalars(statement) if topic_id}

    def _recent_question_ids(self, profile_id: str, assessment_id: str) -> set[str]:
        attempts = list(
            db.session.scalars(
                select(AssessmentAttempt.id)
                .where(
                    AssessmentAttempt.profile_id == profile_id,
                    AssessmentAttempt.assessment_id == assessment_id,
                    AssessmentAttempt.status.in_(("submitted", "expired")),
                )
                .order_by(AssessmentAttempt.created_at.desc())
                .limit(3)
            )
        )
        if not attempts:
            return set()
        return {
            str(question_id)
            for question_id in db.session.scalars(
                select(AssessmentAttemptItem.stable_question_id).where(
                    AssessmentAttemptItem.attempt_id.in_(attempts)
                )
            )
        }

    def _definition_snapshot(
        self, assessment: AssessmentDefinition, question_count: int
    ) -> dict[str, Any]:
        return {
            "assessment_id": str(assessment.id),
            "kind": assessment.kind,
            "title": assessment.title,
            "title_te": assessment.title_te,
            "syllabus_version_id": str(assessment.syllabus_version_id),
            "question_count": question_count,
            "duration_minutes": assessment.duration_minutes,
            "marks_per_question": str(assessment.marks_per_question),
            "negative_marking_numerator": assessment.negative_marking_numerator,
            "negative_marking_denominator": assessment.negative_marking_denominator,
            "difficulty_distribution": assessment.difficulty_distribution,
            "question_types": assessment.question_types,
        }

    def _question_snapshot(
        self, question: AssessmentQuestionVersion, *, was_repeated: bool
    ) -> dict[str, Any]:
        topic = db.session.get(PublishedSyllabusNode, question.topic_node_id)
        unit = db.session.get(PublishedSyllabusNode, question.unit_node_id)
        subject = db.session.get(PublishedSyllabusNode, question.subject_node_id)
        content = question.content or {}
        explanations = question.explanations or {}
        return {
            "stable_question_id": str(question.stable_id),
            "question_version_id": str(question.id),
            "version_number": question.version_number,
            "question_type": question.question_type,
            "difficulty": question.difficulty,
            "topic": {
                "id": str(topic.id) if topic else str(question.topic_node_id),
                "title": topic.title if topic else "Syllabus topic",
                "unit_id": str(unit.id) if unit else str(question.unit_node_id),
                "unit_title": unit.title if unit else "Syllabus unit",
                "subject_id": str(subject.id) if subject else str(question.subject_node_id),
                "subject_title": subject.title if subject else "Syllabus subject",
            },
            "prompt_en": content["prompt_en"],
            "prompt_te": content["prompt_te"],
            "options": content["options"],
            "answer_key": question.answer_key,
            "explanations": {"en": explanations["en"], "te": explanations["te"]},
            "option_explanations": {
                "en": explanations["options_en"],
                "te": explanations["options_te"],
            },
            "source": question.source,
            "was_repeated": was_repeated,
        }

    def _owned_attempt(
        self, profile_id: str, attempt_id: str, *, lock: bool = False
    ) -> AssessmentAttempt:
        statement = select(AssessmentAttempt).where(
            AssessmentAttempt.id == attempt_id,
            AssessmentAttempt.profile_id == profile_id,
        )
        if lock:
            statement = statement.with_for_update()
        attempt = db.session.scalar(statement)
        if attempt is None:
            raise NotFoundError("Assessment attempt not found")
        return attempt

    def _finalize_attempt(self, attempt: AssessmentAttempt, *, expired: bool) -> None:
        items = list(
            db.session.scalars(
                select(AssessmentAttemptItem)
                .where(AssessmentAttemptItem.attempt_id == attempt.id)
                .order_by(AssessmentAttemptItem.position)
            )
        )
        marking = attempt.definition_snapshot
        result = grade_responses(
            [
                {
                    "question_snapshot": item.question_snapshot,
                    "selected_option_id": item.selected_option_id,
                }
                for item in items
            ],
            marking,
        )
        now = datetime.now(UTC)
        duration_seconds = int(marking["duration_minutes"]) * 60
        elapsed = max(0, int((now - _as_utc(attempt.started_at)).total_seconds()))
        attempt.time_spent_seconds = min(elapsed, duration_seconds)
        attempt.submitted_at = now
        attempt.status = "expired" if expired else "submitted"
        attempt.score = Decimal(str(result["score"]))
        attempt.maximum_score = Decimal(str(result["maximum_score"]))
        attempt.correct_count = result["correct_count"]
        attempt.incorrect_count = result["incorrect_count"]
        attempt.unanswered_count = result["unanswered_count"]
        attempt.negative_marks = Decimal(str(result["negative_marks"]))
        for review in result["review"]:
            review["selected_option"] = (
                {
                    "option_id": review["selected_option_id"],
                    "text_en": _option_text(
                        next(
                            item.question_snapshot
                            for item in items
                            if item.stable_question_id == review["question_id"]
                        ),
                        review["selected_option_id"],
                        "en",
                    ),
                    "text_te": _option_text(
                        next(
                            item.question_snapshot
                            for item in items
                            if item.stable_question_id == review["question_id"]
                        ),
                        review["selected_option_id"],
                        "te",
                    ),
                }
                if review["selected_option_id"]
                else None
            )
            review["correct_option"] = {
                "option_id": review["correct_option_id"],
                "text_en": _option_text(
                    next(
                        item.question_snapshot
                        for item in items
                        if item.stable_question_id == review["question_id"]
                    ),
                    review["correct_option_id"],
                    "en",
                ),
                "text_te": _option_text(
                    next(
                        item.question_snapshot
                        for item in items
                        if item.stable_question_id == review["question_id"]
                    ),
                    review["correct_option_id"],
                    "te",
                ),
            }
        result["attempt_id"] = str(attempt.id)
        result["assessment"] = attempt.definition_snapshot
        result["time_spent_seconds"] = attempt.time_spent_seconds
        result["submitted_at"] = now.isoformat()
        attempt.result_snapshot = result

    def _serialize_attempt(
        self, attempt: AssessmentAttempt, *, include_questions: bool = True
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "id": str(attempt.id),
            "assessment": attempt.definition_snapshot,
            "attempt_number": attempt.attempt_number,
            "status": attempt.status,
            "started_at": _as_iso(attempt.started_at),
            "expires_at": _as_iso(attempt.expires_at),
            "submitted_at": _as_iso(attempt.submitted_at),
            "time_spent_seconds": attempt.time_spent_seconds,
            "server_now": datetime.now(UTC).isoformat(),
        }
        if include_questions:
            items = list(
                db.session.scalars(
                    select(AssessmentAttemptItem)
                    .where(AssessmentAttemptItem.attempt_id == attempt.id)
                    .order_by(AssessmentAttemptItem.position)
                )
            )
            result["questions"] = [self._serialize_attempt_item(item) for item in items]
        if attempt.status != "in_progress" and attempt.result_snapshot:
            result["result"] = attempt.result_snapshot
        return result

    def _serialize_attempt_item(self, item: AssessmentAttemptItem) -> dict[str, Any]:
        snapshot = item.question_snapshot
        return {
            "id": str(item.id),
            "question_id": str(item.stable_question_id),
            "position": item.position,
            "question_type": snapshot["question_type"],
            "difficulty": snapshot["difficulty"],
            "topic": snapshot["topic"],
            "prompt_en": snapshot["prompt_en"],
            "prompt_te": snapshot["prompt_te"],
            "options": snapshot["options"],
            "selected_option_id": item.selected_option_id,
            "is_marked_for_review": item.is_marked_for_review,
        }


__all__ = ["AssessmentService", "QuestionGenerator"]
