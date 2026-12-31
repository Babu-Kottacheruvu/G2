"""Authenticated student doubt assistant and admin-only approved-content indexing."""

from __future__ import annotations

from typing import TypeVar, cast

from flask import Blueprint, Response, current_app, g, request
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_permission, require_roles
from app.modules.doubt_assistant.schemas import DoubtAskRequest
from app.modules.doubt_assistant.service import DoubtAssistantService

T = TypeVar("T", bound=BaseModel)
doubt_bp = Blueprint("doubt_assistant", __name__)
admin_doubt_bp = Blueprint("admin_doubt_assistant", __name__)


def _service() -> DoubtAssistantService:
    return cast(DoubtAssistantService, current_app.extensions["doubt_assistant_service"])


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid doubt-assistant payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


@doubt_bp.post("/ask")
@limiter.limit("8 per minute")
@require_roles("student")
def ask_doubt() -> tuple[Response, int]:
    return success_response(
        _service().ask(str(g.current_user.id), _parse(DoubtAskRequest)),
        message="Answer generated from approved course material",
    )


@doubt_bp.get("/conversations")
@limiter.limit("60 per minute")
@require_roles("student")
def list_conversations() -> tuple[Response, int]:
    return success_response(
        {"conversations": _service().list_conversations(str(g.current_user.id))}
    )


@doubt_bp.get("/conversations/<conversation_id>")
@limiter.limit("60 per minute")
@require_roles("student")
def get_conversation(conversation_id: str) -> tuple[Response, int]:
    return success_response(_service().get_history(str(g.current_user.id), conversation_id))


@doubt_bp.delete("/conversations/<conversation_id>")
@limiter.limit("30 per minute")
@require_roles("student")
def delete_conversation(conversation_id: str) -> tuple[Response, int]:
    _service().delete_conversation(str(g.current_user.id), conversation_id)
    return success_response({"deleted": True})


@doubt_bp.get("/suggestions")
@limiter.limit("60 per minute")
@require_roles("student")
def doubt_suggestions() -> tuple[Response, int]:
    return success_response({"suggestions": _service().suggestions()})


@admin_doubt_bp.post("/index")
@limiter.limit("3 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def index_approved_material() -> tuple[Response, int]:
    return success_response(_service().index_approved_content())


__all__ = ["admin_doubt_bp", "doubt_bp"]
