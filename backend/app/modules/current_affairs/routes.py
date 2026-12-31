"""Student current-affairs feed and administrator editorial workflow APIs."""

from __future__ import annotations

from typing import Any, TypeVar, cast

from flask import Blueprint, Response, current_app, g, request
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_permission, require_roles
from app.modules.current_affairs.schemas import (
    CurrentAffairAIRequest,
    CurrentAffairInput,
    CurrentAffairQuizSubmission,
    WorkflowRequest,
)
from app.modules.current_affairs.service import CurrentAffairsService

T = TypeVar("T", bound=BaseModel)
admin_current_affairs_bp = Blueprint("admin_current_affairs", __name__)
student_current_affairs_bp = Blueprint("student_current_affairs", __name__)
CATEGORIES = {
    "andhra_pradesh",
    "national",
    "international",
    "economy",
    "science_technology",
    "environment",
    "government_schemes",
    "appointments",
    "awards",
    "sports",
}


def _service() -> CurrentAffairsService:
    return cast(CurrentAffairsService, current_app.extensions["current_affairs_service"])


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid current-affairs payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


def _admin_guard(func: Any) -> Any:
    return require_roles("admin")(require_permission("can_manage_syllabus")(func))


@admin_current_affairs_bp.get("")
@limiter.limit("60 per minute")
@_admin_guard
def list_admin_affairs() -> tuple[Response, int]:
    category = request.args.get("category")
    if category and category not in CATEGORIES:
        raise BadRequestError("Unsupported current-affairs category")
    state = request.args.get("state")
    if state and state not in {
        "DRAFT",
        "AI_GENERATED",
        "UNDER_REVIEW",
        "VERIFIED",
        "PUBLISHED",
        "ARCHIVED",
    }:
        raise BadRequestError("Unsupported current-affairs workflow state")
    return success_response(
        {
            "entries": _service().list_admin(
                category=category,
                state=state,
                search=request.args.get("q", "")[:120],
            )
        }
    )


@admin_current_affairs_bp.get("/syllabus-options")
@limiter.limit("60 per minute")
@_admin_guard
def syllabus_options() -> tuple[Response, int]:
    return success_response(_service().syllabus_options())


@admin_current_affairs_bp.post("")
@limiter.limit("30 per minute")
@_admin_guard
def create_admin_affair() -> tuple[Response, int]:
    result = _service().create(_parse(CurrentAffairInput), str(g.current_user.id))
    return success_response(
        result, message="Draft created; publication requires verification", status_code=201
    )


@admin_current_affairs_bp.put("/<entry_id>")
@limiter.limit("30 per minute")
@_admin_guard
def update_admin_affair(entry_id: str) -> tuple[Response, int]:
    return success_response(
        _service().update(entry_id, _parse(CurrentAffairInput), str(g.current_user.id))
    )


@admin_current_affairs_bp.post("/generate")
@limiter.limit("5 per minute")
@_admin_guard
def prepare_admin_affair() -> tuple[Response, int]:
    payload = _parse(CurrentAffairAIRequest)
    return success_response(
        _service().generate_with_ai(
            payload.entry_id,
            payload.source_material,
            str(g.current_user.id),
        ),
        message="AI draft prepared and awaiting human review",
    )


@admin_current_affairs_bp.get("/<entry_id>/history")
@limiter.limit("60 per minute")
@_admin_guard
def affair_history(entry_id: str) -> tuple[Response, int]:
    return success_response({"versions": _service().history(entry_id)})


@admin_current_affairs_bp.post("/<entry_id>/submit")
@limiter.limit("30 per minute")
@_admin_guard
def submit_admin_affair(entry_id: str) -> tuple[Response, int]:
    payload = _parse(WorkflowRequest)
    return success_response(
        _service().transition(entry_id, "UNDER_REVIEW", str(g.current_user.id), payload.comments)
    )


@admin_current_affairs_bp.post("/<entry_id>/verify")
@limiter.limit("20 per minute")
@_admin_guard
def verify_admin_affair(entry_id: str) -> tuple[Response, int]:
    payload = _parse(WorkflowRequest)
    return success_response(
        _service().transition(entry_id, "VERIFIED", str(g.current_user.id), payload.comments)
    )


@admin_current_affairs_bp.post("/<entry_id>/publish")
@limiter.limit("20 per minute")
@_admin_guard
def publish_admin_affair(entry_id: str) -> tuple[Response, int]:
    payload = _parse(WorkflowRequest)
    return success_response(
        _service().transition(entry_id, "PUBLISHED", str(g.current_user.id), payload.comments)
    )


@admin_current_affairs_bp.post("/<entry_id>/archive")
@limiter.limit("20 per minute")
@_admin_guard
def archive_admin_affair(entry_id: str) -> tuple[Response, int]:
    payload = _parse(WorkflowRequest)
    return success_response(
        _service().transition(entry_id, "ARCHIVED", str(g.current_user.id), payload.comments)
    )


@student_current_affairs_bp.get("")
@limiter.limit("60 per minute")
@require_roles("student")
def list_student_affairs() -> tuple[Response, int]:
    category = request.args.get("category")
    if category and category not in CATEGORIES:
        raise BadRequestError("Unsupported current-affairs category")
    page = request.args.get("page", default=1, type=int)
    page_size = request.args.get("page_size", default=20, type=int)
    if page is None or page < 1 or page_size is None or not 1 <= page_size <= 50:
        raise BadRequestError("page must be positive and page_size must be between 1 and 50")
    result = _service().list_public(
        str(g.current_user.id),
        category=category,
        start_date=request.args.get("start_date"),
        end_date=request.args.get("end_date"),
        search=request.args.get("q", "")[:120],
        page=page,
        page_size=page_size,
    )
    return success_response(result)


@student_current_affairs_bp.get("/bookmarks")
@limiter.limit("60 per minute")
@require_roles("student")
def list_student_bookmarks() -> tuple[Response, int]:
    return success_response({"items": _service().list_bookmarks(str(g.current_user.id))})


@student_current_affairs_bp.get("/<entry_id>")
@limiter.limit("60 per minute")
@require_roles("student")
def get_student_affair(entry_id: str) -> tuple[Response, int]:
    return success_response(_service().get_public(entry_id, str(g.current_user.id)))


@student_current_affairs_bp.put("/<entry_id>/bookmark")
@limiter.limit("60 per minute")
@require_roles("student")
def bookmark_student_affair(entry_id: str) -> tuple[Response, int]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("saved"), bool):
        raise BadRequestError("A boolean 'saved' value is required")
    return success_response(
        _service().toggle_bookmark(str(g.current_user.id), entry_id, payload["saved"])
    )


@student_current_affairs_bp.post("/<entry_id>/quiz")
@limiter.limit("30 per minute")
@require_roles("student")
def submit_student_affair_quiz(entry_id: str) -> tuple[Response, int]:
    payload = _parse(CurrentAffairQuizSubmission)
    return success_response(_service().submit_quiz(entry_id, payload.answers))


__all__ = ["admin_current_affairs_bp", "student_current_affairs_bp"]
