"""Admin scheduling and student calendar API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any, TypeVar

from flask import Blueprint, Response, current_app, g, request
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_auth, require_permission, require_roles
from app.modules.scheduling.schemas import (
    ScheduleCompletionUpdate,
    ScheduleConfig,
    TeacherPersonaCreate,
    TeacherPersonaUpdate,
    TopicDependenciesUpdate,
)
from app.modules.scheduling.service import SchedulingService

admin_scheduling_bp = Blueprint("admin_scheduling", __name__)
admin_teachers_bp = Blueprint("admin_teachers", __name__)
student_scheduling_bp = Blueprint("student_scheduling", __name__)
T = TypeVar("T", bound=BaseModel)


def _service() -> SchedulingService:
    service: SchedulingService = current_app.extensions["scheduling_service"]
    return service


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid scheduling payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


def _admin_guard(func: Any) -> Any:
    return require_roles("admin")(require_permission("can_manage_syllabus")(func))


@admin_teachers_bp.get("")
@limiter.limit("60 per minute")
@_admin_guard
def list_teachers() -> tuple[Response, int]:
    return success_response({"teachers": _service().list_personas()})


@admin_teachers_bp.post("")
@limiter.limit("30 per minute")
@_admin_guard
def create_teacher() -> tuple[Response, int]:
    payload = _parse(TeacherPersonaCreate)
    result = _service().create_persona(payload, str(g.current_user.id))
    return success_response(result, message="Fictional AI teacher created", status_code=201)


@admin_teachers_bp.put("/<persona_id>")
@limiter.limit("30 per minute")
@_admin_guard
def update_teacher(persona_id: str) -> tuple[Response, int]:
    payload = _parse(TeacherPersonaUpdate)
    return success_response(_service().update_persona(persona_id, payload))


@admin_scheduling_bp.post("/preview")
@limiter.limit("20 per minute")
@_admin_guard
def preview_schedule() -> tuple[Response, int]:
    payload = _parse(ScheduleConfig)
    result = _service().preview(payload, str(g.current_user.id))
    return success_response(result, message="Schedule draft generated", status_code=201)


@admin_scheduling_bp.get("/plans")
@limiter.limit("60 per minute")
@_admin_guard
def list_plans() -> tuple[Response, int]:
    plans = _service().list_plans(
        cohort=request.args.get("cohort", "default"),
        learning_path=request.args.get("learning_path", "group2"),
    )
    return success_response({"plans": plans})


@admin_scheduling_bp.get("/plans/<plan_id>")
@limiter.limit("60 per minute")
@_admin_guard
def get_plan(plan_id: str) -> tuple[Response, int]:
    return success_response(_service().get_plan(plan_id))


@admin_scheduling_bp.post("/plans/<plan_id>/recalculate")
@limiter.limit("20 per minute")
@_admin_guard
def recalculate_plan(plan_id: str) -> tuple[Response, int]:
    return success_response(_service().recalculate(plan_id), message="Schedule recalculated")


@admin_scheduling_bp.post("/plans/<plan_id>/publish")
@limiter.limit("10 per minute")
@_admin_guard
def publish_plan(plan_id: str) -> tuple[Response, int]:
    return success_response(
        _service().publish(plan_id, str(g.current_user.id)),
        message="Schedule published",
    )


@admin_scheduling_bp.put("/versions/<version_id>/topics/<topic_id>/dependencies")
@limiter.limit("30 per minute")
@_admin_guard
def update_dependencies(version_id: str, topic_id: str) -> tuple[Response, int]:
    payload = _parse(TopicDependenciesUpdate)
    return success_response(
        _service().set_dependencies(
            version_id, topic_id, payload.depends_on_topic_ids, str(g.current_user.id)
        ),
        message="Topic dependencies saved",
    )


@student_scheduling_bp.get("/me/calendar")
@limiter.limit("60 per minute")
@require_auth
def student_calendar() -> tuple[Response, int]:
    start_text = request.args.get("start_date", date.today().isoformat())
    end_text = request.args.get("end_date", (date.today()).isoformat())
    try:
        start_date = date.fromisoformat(start_text)
        end_date = date.fromisoformat(end_text)
    except ValueError as exc:
        raise BadRequestError("Calendar dates must use YYYY-MM-DD") from exc
    data = _service().student_calendar(
        str(g.current_user.id),
        start_date=start_date,
        end_date=end_date,
        learning_path=request.args.get("learning_path", "group2"),
        cohort=request.args.get("cohort", "default"),
    )
    return success_response(data)


@student_scheduling_bp.get("/classes/<schedule_entry_id>/teaching-context")
@limiter.limit("60 per minute")
@require_auth
def teaching_context(schedule_entry_id: str) -> tuple[Response, int]:
    return success_response(_service().teaching_context(schedule_entry_id))


@student_scheduling_bp.put("/me/calendar/<schedule_entry_id>/completion")
@limiter.limit("30 per minute")
@require_auth
def update_completion(schedule_entry_id: str) -> tuple[Response, int]:
    payload = _parse(ScheduleCompletionUpdate)
    return success_response(
        _service().set_completion(str(g.current_user.id), schedule_entry_id, payload.completed),
        message="Topic progress updated",
    )


__all__ = [
    "admin_scheduling_bp",
    "admin_teachers_bp",
    "student_scheduling_bp",
]
