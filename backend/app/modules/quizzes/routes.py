"""Administrator question-bank and student assessment APIs."""

from __future__ import annotations

from typing import TypeVar

from flask import Blueprint, Response, current_app, g, request
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_permission, require_roles
from app.modules.quizzes.schemas import (
    AssessmentDefinitionCreate,
    AssessmentReviewRequest,
    AttemptAnswerBatch,
    AttemptStartRequest,
    AttemptSubmitRequest,
    QuestionDraft,
    QuestionGenerationRequest,
    QuestionReviewRequest,
    QuestionUpdateRequest,
)
from app.modules.quizzes.service import AssessmentService

T = TypeVar("T", bound=BaseModel)

admin_question_bank_bp = Blueprint("admin_question_bank", __name__)
admin_assessments_bp = Blueprint("admin_assessments", __name__)
student_assessments_bp = Blueprint("student_assessments", __name__)
teacher_quizzes_bp = Blueprint("teacher_quizzes", __name__)


def _service() -> AssessmentService:
    service: AssessmentService = current_app.extensions["assessment_service"]
    return service


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid assessment payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


@admin_question_bank_bp.get("/questions")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def list_questions() -> tuple[Response, int]:
    status = request.args.get("verification_status")
    if status is not None and status not in {"draft", "pending_review", "verified", "rejected"}:
        raise BadRequestError("Unsupported question verification status")
    try:
        limit = min(200, max(1, int(request.args.get("limit", "100"))))
    except ValueError as exc:
        raise BadRequestError("Question limit must be a positive integer") from exc
    return success_response(
        _service().list_questions(
            syllabus_version_id=request.args.get("syllabus_version_id"),
            verification_status=status,
            limit=limit,
        )
    )


@admin_question_bank_bp.post("/questions")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def create_question() -> tuple[Response, int]:
    payload = _parse(QuestionDraft)
    return success_response(
        _service().create_question(payload, str(g.current_user.id)),
        status_code=201,
        message="Question saved as an unverified draft",
    )


@admin_question_bank_bp.put("/questions/<stable_id>")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def update_question(stable_id: str) -> tuple[Response, int]:
    payload = _parse(QuestionUpdateRequest)
    return success_response(
        _service().update_question(stable_id, payload.question, str(g.current_user.id)),
        message="A new unverified question version was created",
    )


@admin_question_bank_bp.post("/questions/generate")
@limiter.limit("5 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def generate_question() -> tuple[Response, int]:
    payload = _parse(QuestionGenerationRequest)
    return success_response(
        _service().generate_question(payload, str(g.current_user.id)),
        status_code=201,
        message="AI question generated as a draft for human verification",
    )


@admin_question_bank_bp.post("/questions/<stable_id>/review")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_approve_content")
def review_question(stable_id: str) -> tuple[Response, int]:
    payload = _parse(QuestionReviewRequest)
    return success_response(
        _service().review_question(stable_id, payload, str(g.current_user.id)),
        message="Question verification decision saved",
    )


@admin_assessments_bp.get("")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def list_admin_assessments() -> tuple[Response, int]:
    return success_response(_service().list_assessments(admin=True))


@admin_assessments_bp.post("")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def create_assessment() -> tuple[Response, int]:
    payload = _parse(AssessmentDefinitionCreate)
    return success_response(
        _service().create_assessment(payload, str(g.current_user.id)),
        status_code=201,
        message="Assessment saved as a draft",
    )


@admin_assessments_bp.post("/<assessment_id>/publish")
@limiter.limit("20 per minute")
@require_roles("admin")
@require_permission("can_publish_content")
def publish_assessment(assessment_id: str) -> tuple[Response, int]:
    return success_response(
        _service().publish_assessment(assessment_id, str(g.current_user.id)),
        message="Assessment published",
    )


@admin_assessments_bp.post("/<assessment_id>/submit")
@limiter.limit("20 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def submit_admin_assessment(assessment_id: str) -> tuple[Response, int]:
    return success_response(
        _service().submit_assessment(assessment_id, str(g.current_user.id)),
        message="Assessment submitted for administrative review",
    )


@admin_assessments_bp.post("/<assessment_id>/review")
@limiter.limit("20 per minute")
@require_roles("admin")
@require_permission("can_approve_content")
def review_assessment(assessment_id: str) -> tuple[Response, int]:
    payload = _parse(AssessmentReviewRequest)
    return success_response(
        _service().review_assessment(
            assessment_id,
            payload,
            str(g.current_user.id),
        ),
        message=(
            "Assessment approved for publication"
            if payload.approved
            else "Revision requested"
        ),
    )


@teacher_quizzes_bp.get("/questions")
@limiter.limit("60 per minute")
@require_roles("teacher")
def list_teacher_questions() -> tuple[Response, int]:
    return success_response(
        _service().list_teacher_questions(str(g.current_user.id))
    )


@teacher_quizzes_bp.get("/assessments")
@limiter.limit("60 per minute")
@require_roles("teacher")
def list_teacher_assessments() -> tuple[Response, int]:
    return success_response(
        _service().list_teacher_assessments(str(g.current_user.id))
    )


@teacher_quizzes_bp.post("/questions")
@limiter.limit("30 per minute")
@require_roles("teacher")
def create_teacher_question() -> tuple[Response, int]:
    payload = _parse(QuestionDraft)
    return success_response(
        _service().create_teacher_question(payload, str(g.current_user.id)),
        status_code=201,
        message="Question submitted for administrative review",
    )


@teacher_quizzes_bp.post("/assessments")
@limiter.limit("20 per minute")
@require_roles("teacher")
def create_teacher_assessment() -> tuple[Response, int]:
    payload = _parse(AssessmentDefinitionCreate)
    return success_response(
        _service().create_teacher_assessment(payload, str(g.current_user.id)),
        status_code=201,
        message="Quiz draft created",
    )


@teacher_quizzes_bp.post("/assessments/<assessment_id>/submit")
@limiter.limit("20 per minute")
@require_roles("teacher")
def submit_teacher_assessment(assessment_id: str) -> tuple[Response, int]:
    return success_response(
        _service().submit_assessment(assessment_id, str(g.current_user.id)),
        message="Quiz submitted for administrative review",
    )


@student_assessments_bp.get("")
@limiter.limit("60 per minute")
@require_roles("student")
def list_student_assessments() -> tuple[Response, int]:
    return success_response(_service().list_assessments(admin=False))


@student_assessments_bp.post("/<assessment_id>/attempts")
@limiter.limit("20 per minute")
@require_roles("student")
def start_attempt(assessment_id: str) -> tuple[Response, int]:
    payload = _parse(AttemptStartRequest)
    return success_response(
        _service().start_attempt(str(g.current_user.id), assessment_id, payload),
        status_code=201,
    )


@student_assessments_bp.get("/attempts")
@limiter.limit("60 per minute")
@require_roles("student")
def list_attempts() -> tuple[Response, int]:
    try:
        limit = min(100, max(1, int(request.args.get("limit", "50"))))
    except ValueError as exc:
        raise BadRequestError("Attempt limit must be a positive integer") from exc
    return success_response(_service().list_attempts(str(g.current_user.id), limit=limit))


@student_assessments_bp.get("/attempts/<attempt_id>")
@limiter.limit("60 per minute")
@require_roles("student")
def get_attempt(attempt_id: str) -> tuple[Response, int]:
    return success_response(_service().get_attempt(str(g.current_user.id), attempt_id))


@student_assessments_bp.put("/attempts/<attempt_id>/answers")
@limiter.limit("60 per minute")
@require_roles("student")
def save_answers(attempt_id: str) -> tuple[Response, int]:
    payload = _parse(AttemptAnswerBatch)
    return success_response(_service().save_answers(str(g.current_user.id), attempt_id, payload))


@student_assessments_bp.post("/attempts/<attempt_id>/submit")
@limiter.limit("20 per minute")
@require_roles("student")
def submit_attempt(attempt_id: str) -> tuple[Response, int]:
    payload = _parse(AttemptSubmitRequest)
    profile_id = str(g.current_user.id)
    result = _service().submit_attempt(
        profile_id,
        attempt_id,
        payload.submission_key,
    )
    current_app.extensions["student_learning_service"].sync_revision_tasks(profile_id)
    return success_response(result, message="Assessment submitted and graded")


@student_assessments_bp.get("/analytics")
@limiter.limit("30 per minute")
@require_roles("student")
def student_analytics() -> tuple[Response, int]:
    return success_response(_service().analytics(str(g.current_user.id)))


__all__ = [
    "admin_assessments_bp",
    "admin_question_bank_bp",
    "student_assessments_bp",
    "teacher_quizzes_bp",
]
