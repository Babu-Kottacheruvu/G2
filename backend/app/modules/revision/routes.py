"""Student dashboard, learning analytics, and spaced-revision APIs."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, Response, current_app, g, request
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_roles
from app.modules.revision.schemas import RevisionCompleteRequest
from app.modules.revision.service import StudentLearningService

student_learning_bp = Blueprint("student_learning", __name__)


def _service() -> StudentLearningService:
    service: StudentLearningService = current_app.extensions["student_learning_service"]
    return service


@student_learning_bp.get("/dashboard")
@limiter.limit("60 per minute")
@require_roles("student")
def student_dashboard() -> tuple[Response, int]:
    user = g.current_user
    return success_response(
        _service().dashboard(str(user.id), getattr(user, "full_name", None))
    )


@student_learning_bp.get("/analytics")
@limiter.limit("30 per minute")
@require_roles("student")
def learning_analytics() -> tuple[Response, int]:
    return success_response(_service().analytics(str(g.current_user.id)))


@student_learning_bp.post("/revision/sync")
@limiter.limit("20 per minute")
@require_roles("student")
def sync_revision_schedule() -> tuple[Response, int]:
    return success_response(_service().sync_revision_tasks(str(g.current_user.id)))


@student_learning_bp.get("/revision/tasks")
@limiter.limit("60 per minute")
@require_roles("student")
def list_revision_tasks() -> tuple[Response, int]:
    start_text = request.args.get("start_date")
    end_text = request.args.get("end_date")
    try:
        start = date.fromisoformat(start_text) if start_text else None
        end = date.fromisoformat(end_text) if end_text else None
    except ValueError as exc:
        raise BadRequestError("Revision dates must use YYYY-MM-DD") from exc
    if start and end and end < start:
        raise BadRequestError("Revision date range must end on or after its start date")
    try:
        limit = min(200, max(1, int(request.args.get("limit", "100"))))
    except ValueError as exc:
        raise BadRequestError("Revision task limit must be a positive integer") from exc
    return success_response(
        _service().list_revision_tasks(
            str(g.current_user.id),
            start_date=start,
            end_date=end,
            limit=limit,
        )
    )


@student_learning_bp.post("/revision/tasks/<task_id>/complete")
@limiter.limit("30 per minute")
@require_roles("student")
def complete_revision_task(task_id: str) -> tuple[Response, int]:
    payload = request.get_json(silent=True) or {}
    try:
        parsed = RevisionCompleteRequest.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid revision completion payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc
    return success_response(
        _service().complete_revision(
            str(g.current_user.id),
            task_id,
            assessment_attempt_id=parsed.assessment_attempt_id,
        ),
        message="Revision review recorded",
    )


@student_learning_bp.post("/revision/tasks/<task_id>/start")
@limiter.limit("30 per minute")
@require_roles("student")
def start_revision_task(task_id: str) -> tuple[Response, int]:
    return success_response(
        _service().start_revision(str(g.current_user.id), task_id),
        message="Revision timer started",
    )


@student_learning_bp.get("/revision/history")
@limiter.limit("60 per minute")
@require_roles("student")
def revision_history() -> tuple[Response, int]:
    return success_response(
        {"reviews": _service().revision_history(str(g.current_user.id))}
    )


@student_learning_bp.get("/revision/notifications")
@limiter.limit("60 per minute")
@require_roles("student")
def revision_notifications() -> tuple[Response, int]:
    return success_response(_service().revision_notifications(str(g.current_user.id)))


@student_learning_bp.put("/revision/notifications/<notification_id>/read")
@limiter.limit("60 per minute")
@require_roles("student")
def mark_revision_notification_read(notification_id: str) -> tuple[Response, int]:
    return success_response(
        _service().mark_notification_read(str(g.current_user.id), notification_id)
    )


__all__ = ["student_learning_bp"]
