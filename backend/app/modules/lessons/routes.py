"""Administrative lesson-generation, review, and student publication API."""

from __future__ import annotations

from typing import Any, TypeVar, cast

from flask import Blueprint, Flask, Response, current_app, g, request
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError
from werkzeug.local import LocalProxy

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_permission, require_roles
from app.modules.lessons.schemas import (
    ApprovedReferenceCreate,
    ClassroomCompletionRequest,
    ClassroomProgressUpdate,
    ClassroomQuizSubmission,
    LessonEditRequest,
    LessonGenerationRequest,
    LessonReviewRequest,
)
from app.modules.lessons.service import LessonGenerationService

T = TypeVar("T", bound=BaseModel)
admin_lessons_bp = Blueprint("admin_lessons", __name__)
student_lessons_bp = Blueprint("student_lessons", __name__)


def _service() -> LessonGenerationService:
    service: LessonGenerationService = current_app.extensions["lesson_generation_service"]
    return service


def _application() -> Flask:
    return cast(LocalProxy[Flask], current_app)._get_current_object()


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid lesson payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


def _admin_guard(func: Any) -> Any:
    return require_roles("admin")(require_permission("can_manage_syllabus")(func))


def _staff_guard(func: Any) -> Any:
    return require_roles("admin", "teacher")(require_permission("can_review_ai_lessons")(func))


def _approval_guard(func: Any) -> Any:
    return require_roles("admin")(require_permission("can_approve_content")(func))


def _publication_guard(func: Any) -> Any:
    return require_roles("admin")(require_permission("can_publish_content")(func))


@admin_lessons_bp.get("/references")
@limiter.limit("60 per minute")
@_staff_guard
def list_references() -> tuple[Response, int]:
    return success_response({
        "references": _service().list_references(
            approved_only=g.current_user.role != "admin"
        )
    })


@admin_lessons_bp.post("/references")
@limiter.limit("20 per minute")
@_admin_guard
def create_reference() -> tuple[Response, int]:
    payload = _parse(ApprovedReferenceCreate)
    return success_response(
        _service().create_reference(payload, str(g.current_user.id)),
        message="Reference saved for administrator approval",
        status_code=201,
    )


@admin_lessons_bp.post("/references/<reference_id>/approve")
@limiter.limit("20 per minute")
@_admin_guard
def approve_reference(reference_id: str) -> tuple[Response, int]:
    return success_response(
        _service().approve_reference(reference_id, str(g.current_user.id)),
        message="Lesson reference approved",
    )


@admin_lessons_bp.get("/teacher-personas")
@limiter.limit("60 per minute")
@_staff_guard
def list_teacher_personas() -> tuple[Response, int]:
    return success_response({
        "teachers": _service().list_teacher_personas(
            str(g.current_user.id),
            g.current_user.role,
        )
    })


@admin_lessons_bp.post("/generations")
@limiter.limit("5 per minute")
@_staff_guard
def create_generation() -> tuple[Response, int]:
    payload = _parse(LessonGenerationRequest)
    job, should_submit = _service().create_generation(
        payload,
        str(g.current_user.id),
        g.current_user.role,
    )
    if should_submit:
        executor = current_app.extensions["lesson_generation_executor"]
        _service().submit_job(
            executor,
            _application(),
            str(job["id"]),
        )
    return success_response(
        job,
        message="Lesson generation queued" if should_submit else "Approved lesson cache reused",
        status_code=202,
    )


@admin_lessons_bp.get("/generations/<job_id>")
@limiter.limit("60 per minute")
@_staff_guard
def get_generation(job_id: str) -> tuple[Response, int]:
    service = _service()
    service.authorize_generation_job(
        job_id,
        str(g.current_user.id),
        g.current_user.role,
    )
    service.ensure_job_submitted(
        current_app.extensions["lesson_generation_executor"],
        _application(),
        job_id,
    )
    return success_response(service.get_job(job_id))


@admin_lessons_bp.get("")
@limiter.limit("60 per minute")
@_staff_guard
def list_lessons() -> tuple[Response, int]:
    status = request.args.get("status")
    allowed_statuses = {
        "pending_review",
        "approved",
        "published",
        "rejected",
        "archived",
        "generated",
        "under_review",
        "needs_revision",
    }
    if status is not None and status not in allowed_statuses:
        raise BadRequestError("Unsupported lesson status filter")
    return success_response(
        {
            "lessons": _service().list_lessons(
                status,
                actor_id=str(g.current_user.id),
                actor_role=g.current_user.role,
            )
        }
    )


@admin_lessons_bp.get("/<lesson_id>")
@limiter.limit("60 per minute")
@_staff_guard
def get_lesson(lesson_id: str) -> tuple[Response, int]:
    return success_response(
        _service().get_lesson(
            lesson_id,
            actor_id=str(g.current_user.id),
            actor_role=g.current_user.role,
        )
    )


@admin_lessons_bp.put("/<lesson_id>")
@limiter.limit("30 per minute")
@_staff_guard
def update_lesson(lesson_id: str) -> tuple[Response, int]:
    payload = _parse(LessonEditRequest)
    return success_response(
        _service().update_lesson(
            lesson_id,
            payload,
            actor_id=str(g.current_user.id),
            actor_role=g.current_user.role,
        )
    )


@admin_lessons_bp.post("/<lesson_id>/submit")
@limiter.limit("20 per minute")
@_staff_guard
def submit_lesson(lesson_id: str) -> tuple[Response, int]:
    return success_response(
        _service().submit_lesson(
            lesson_id,
            actor_id=str(g.current_user.id),
            actor_role=g.current_user.role,
        ),
        message="Lesson submitted for administrative review",
    )


@admin_lessons_bp.get("/<lesson_id>/history")
@limiter.limit("60 per minute")
@_staff_guard
def lesson_history(lesson_id: str) -> tuple[Response, int]:
    return success_response(
        _service().lesson_history(
            lesson_id,
            actor_id=str(g.current_user.id),
            actor_role=g.current_user.role,
        )
    )


@admin_lessons_bp.post("/<lesson_id>/approve")
@limiter.limit("20 per minute")
@_approval_guard
def approve_lesson(lesson_id: str) -> tuple[Response, int]:
    payload = _parse(LessonReviewRequest)
    return success_response(
        _service().approve_lesson(
            lesson_id,
            payload,
            str(g.current_user.id),
            g.current_user.role,
        ),
        message="Lesson approved; it is not published yet",
    )


@admin_lessons_bp.post("/<lesson_id>/reject")
@limiter.limit("20 per minute")
@_approval_guard
def reject_lesson(lesson_id: str) -> tuple[Response, int]:
    payload = _parse(LessonReviewRequest)
    return success_response(
        _service().reject_lesson(
            lesson_id,
            payload,
            str(g.current_user.id),
            g.current_user.role,
        ),
        message="Lesson rejected",
    )


@admin_lessons_bp.post("/<lesson_id>/publish")
@limiter.limit("10 per minute")
@_publication_guard
def publish_lesson(lesson_id: str) -> tuple[Response, int]:
    return success_response(
        _service().publish_lesson(
            lesson_id,
            str(g.current_user.id),
            g.current_user.role,
        ),
        message="Approved lesson published",
    )


@student_lessons_bp.get("/active")
@limiter.limit("60 per minute")
@require_roles("student")
def active_lesson() -> tuple[Response, int]:
    version_id = request.args.get("syllabus_version_id")
    topic_id = request.args.get("topic_id")
    if not version_id or not topic_id:
        raise BadRequestError("syllabus_version_id and topic_id are required")
    return success_response(
        _service().active_lesson(str(g.current_user.id), version_id, topic_id)
    )


@student_lessons_bp.get("/classroom")
@limiter.limit("60 per minute")
@require_roles("student")
def classroom_entries() -> tuple[Response, int]:
    return success_response(_service().list_classroom_entries(str(g.current_user.id)))


@student_lessons_bp.get("/classroom/<schedule_entry_id>")
@limiter.limit("60 per minute")
@require_roles("student")
def classroom_detail(schedule_entry_id: str) -> tuple[Response, int]:
    language = request.args.get("language", "en")
    if language not in {"en", "te"}:
        raise BadRequestError("language must be 'en' or 'te'")
    return success_response(
        _service().get_classroom(
            str(g.current_user.id),
            schedule_entry_id,
            language,
        )
    )


@student_lessons_bp.put("/classroom/<schedule_entry_id>/progress")
@limiter.limit("60 per minute")
@require_roles("student")
def update_classroom_progress(schedule_entry_id: str) -> tuple[Response, int]:
    payload = _parse(ClassroomProgressUpdate)
    return success_response(
        _service().save_classroom_progress(
            str(g.current_user.id),
            schedule_entry_id,
            payload,
        ),
        message="Classroom progress saved",
    )


@student_lessons_bp.post("/classroom/<schedule_entry_id>/complete")
@limiter.limit("20 per minute")
@require_roles("student")
def complete_classroom(schedule_entry_id: str) -> tuple[Response, int]:
    payload = _parse(ClassroomCompletionRequest)
    profile_id = str(g.current_user.id)
    result = _service().complete_classroom(
        profile_id,
        schedule_entry_id,
        confirmed=payload.confirmed,
    )
    current_app.extensions["student_learning_service"].sync_revision_tasks(profile_id)
    return success_response(result, message="Lesson completed; topic quiz unlocked")


@student_lessons_bp.get("/classroom/<schedule_entry_id>/quiz")
@limiter.limit("30 per minute")
@require_roles("student")
def get_classroom_quiz(schedule_entry_id: str) -> tuple[Response, int]:
    return success_response(
        _service().classroom_quiz(
            str(g.current_user.id),
            schedule_entry_id,
        )
    )


@student_lessons_bp.post("/classroom/<schedule_entry_id>/quiz")
@limiter.limit("20 per minute")
@require_roles("student")
def submit_classroom_quiz(schedule_entry_id: str) -> tuple[Response, int]:
    payload = _parse(ClassroomQuizSubmission)
    return success_response(
        _service().classroom_quiz(
            str(g.current_user.id),
            schedule_entry_id,
            payload.answers,
        )
    )


__all__ = ["admin_lessons_bp", "student_lessons_bp"]
