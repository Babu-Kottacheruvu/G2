"""HTTP routes for official APPSC notification extraction and syllabus publication."""

from __future__ import annotations

from io import BytesIO
from typing import Any, TypeVar

from flask import Blueprint, Response, current_app, g, request, send_file
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.auth.dependencies import require_auth, require_permission, require_roles
from app.modules.official_syllabus.schemas import (
    ApprovalRequest,
    RejectionRequest,
    SyllabusEditRequest,
)
from app.modules.official_syllabus.service import NotificationExtractionService

T = TypeVar("T", bound=BaseModel)

admin_notifications_bp = Blueprint("admin_notifications", __name__)
syllabus_bp = Blueprint("syllabus", __name__)


def _service() -> NotificationExtractionService:
    service: NotificationExtractionService = current_app.extensions[
        "notification_extraction_service"
    ]
    return service


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid syllabus payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


def _admin_guard(func: Any) -> Any:
    """Admin role plus DB-backed syllabus-management permission."""
    return require_roles("admin")(require_permission("can_manage_syllabus")(func))


@admin_notifications_bp.post("/upload")
@limiter.limit("10 per minute")
@_admin_guard
def upload() -> tuple[Response, int]:
    upload_file = request.files.get("file")
    if upload_file is None or not upload_file.filename:
        raise BadRequestError("Multipart field 'file' with a PDF is required", code="missing_file")
    data = upload_file.read()
    revision_of_id = request.form.get("revision_of_id") or None
    result = _service().upload(
        upload_file.filename, data, str(g.current_user.id), revision_of_id=revision_of_id
    )
    return success_response(result, message="Official notification uploaded", status_code=201)


@admin_notifications_bp.get("")
@limiter.limit("60 per minute")
@_admin_guard
def list_uploads() -> tuple[Response, int]:
    from app.modules.official_syllabus.service import _serialize_notification

    service: NotificationExtractionService = _service()
    items = [_serialize_notification(item) for item in service.repo.list_notifications()]
    versions = [service._serialize_version(v) for v in service.repo.list_versions()]
    return success_response({"notifications": items, "versions": versions})


@admin_notifications_bp.get("/<notification_id>/document")
@limiter.limit("60 per minute")
@_admin_guard
def document(notification_id: str) -> Response:
    data, filename = _service().get_document(notification_id)
    return send_file(
        BytesIO(data),
        mimetype="application/pdf",
        as_attachment=False,
        download_name=filename,
    )


@admin_notifications_bp.post("/<notification_id>/extract")
@limiter.limit("5 per minute")
@_admin_guard
def extract(notification_id: str) -> tuple[Response, int]:
    result = _service().extract(notification_id)
    return success_response(result, message="Extraction completed; human verification required")


@admin_notifications_bp.get("/<notification_id>/preview")
@limiter.limit("60 per minute")
@_admin_guard
def preview(notification_id: str) -> tuple[Response, int]:
    return success_response(_service().get_preview(notification_id))


@admin_notifications_bp.put("/<notification_id>/syllabus")
@limiter.limit("30 per minute")
@_admin_guard
def update_syllabus(notification_id: str) -> tuple[Response, int]:
    payload = _parse(SyllabusEditRequest)
    result = _service().update_syllabus(notification_id, payload, str(g.current_user.id))
    return success_response(result, message="Syllabus draft saved")


@admin_notifications_bp.post("/<notification_id>/approve")
@limiter.limit("20 per minute")
@_admin_guard
def approve(notification_id: str) -> tuple[Response, int]:
    payload = _parse(ApprovalRequest)
    result = _service().approve(notification_id, payload, str(g.current_user.id))
    return success_response(result, message="Syllabus version published after human verification")


@admin_notifications_bp.post("/<notification_id>/reject")
@limiter.limit("20 per minute")
@_admin_guard
def reject(notification_id: str) -> tuple[Response, int]:
    payload = _parse(RejectionRequest)
    result = _service().reject(notification_id, payload.reason, str(g.current_user.id))
    return success_response(result, message="Extraction rejected")


@syllabus_bp.get("/active")
@limiter.limit("60 per minute")
@require_auth
def active_syllabus() -> tuple[Response, int]:
    return success_response(_service().get_active_syllabus())
