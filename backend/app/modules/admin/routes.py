"""Role-protected administrator and assigned-teacher portal APIs."""

from __future__ import annotations

from typing import TypeVar

from flask import Blueprint, Response, current_app, g, request
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import BadRequestError, ValidationError
from app.common.responses import success_response
from app.extensions.limiter import limiter
from app.modules.admin.schemas import (
    PortalSettingsUpdate,
    RolePermissionUpdate,
    TeacherAssignmentCreate,
    TeacherAssignmentUpdate,
    UserInviteRequest,
    UserUpdateRequest,
)
from app.modules.admin.service import AdminPortalService
from app.modules.auth.dependencies import require_permission, require_roles

admin_portal_bp = Blueprint("admin_portal", __name__)
teacher_portal_bp = Blueprint("teacher_portal", __name__)
T = TypeVar("T", bound=BaseModel)


def _service() -> AdminPortalService:
    return current_app.extensions["admin_portal_service"]


def _parse(model: type[T]) -> T:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise BadRequestError("A JSON object body is required")
    try:
        return model.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(
            "Invalid portal payload",
            code="invalid_payload",
            details={"errors": exc.errors(include_url=False)},
        ) from exc


def _page_args(*, max_page_size: int = 100) -> tuple[int, int]:
    try:
        page = max(1, int(request.args.get("page", "1")))
        page_size = min(max_page_size, max(1, int(request.args.get("page_size", "25"))))
    except ValueError as exc:
        raise BadRequestError("Pagination values must be positive integers") from exc
    return page, page_size


@admin_portal_bp.get("/dashboard")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def admin_dashboard() -> tuple[Response, int]:
    return success_response(_service().dashboard())


@admin_portal_bp.get("/users")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def list_users() -> tuple[Response, int]:
    page, page_size = _page_args()
    role = request.args.get("role")
    if role and role not in {"student", "teacher", "admin"}:
        raise BadRequestError("Unsupported user role filter")
    active_text = request.args.get("active")
    if active_text not in (None, "true", "false"):
        raise BadRequestError("The active filter must be true or false")
    return success_response(
        _service().list_users(
            query=request.args.get("q"),
            role=role,
            active=(active_text == "true") if active_text is not None else None,
            page=page,
            page_size=page_size,
        )
    )


@admin_portal_bp.post("/users")
@limiter.limit("20 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def invite_user() -> tuple[Response, int]:
    payload = _parse(UserInviteRequest)
    return success_response(
        _service().invite_user(payload, str(g.current_user.id)),
        status_code=201,
        message="Invitation sent",
    )


@admin_portal_bp.patch("/users/<user_id>")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def update_user(user_id: str) -> tuple[Response, int]:
    payload = _parse(UserUpdateRequest)
    return success_response(
        _service().update_user(user_id, payload, str(g.current_user.id)),
        message="User updated",
    )


@admin_portal_bp.get("/roles")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def list_roles() -> tuple[Response, int]:
    return success_response(_service().list_roles())


@admin_portal_bp.put("/roles/<role_id>/permissions")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def update_role_permissions(role_id: str) -> tuple[Response, int]:
    payload = _parse(RolePermissionUpdate)
    return success_response(
        _service().update_role_permissions(
            role_id,
            payload.model_dump(),
            str(g.current_user.id),
        ),
        message="Role permissions updated",
    )


@admin_portal_bp.get("/audit-logs")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_users")
def audit_logs() -> tuple[Response, int]:
    page, page_size = _page_args(max_page_size=100)
    action = request.args.get("action")
    return success_response(
        _service().list_audit_logs(page=page, page_size=page_size, action=action)
    )


@admin_portal_bp.get("/settings")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def get_portal_settings() -> tuple[Response, int]:
    return success_response(_service().get_settings())


@admin_portal_bp.put("/settings")
@limiter.limit("20 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def update_portal_settings() -> tuple[Response, int]:
    payload = _parse(PortalSettingsUpdate)
    updates = {
        key: value
        for key, value in payload.model_dump().items()
        if value is not None
    }
    return success_response(
        _service().update_settings(updates, str(g.current_user.id)),
        message="Application settings updated",
    )


@admin_portal_bp.get("/teacher-assignments")
@limiter.limit("60 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def list_teacher_assignments() -> tuple[Response, int]:
    return success_response(_service().list_teacher_assignments())


@admin_portal_bp.post("/teacher-assignments")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def create_teacher_assignment() -> tuple[Response, int]:
    payload = _parse(TeacherAssignmentCreate)
    return success_response(
        _service().create_teacher_assignment(payload, str(g.current_user.id)),
        status_code=201,
        message="Teacher assignment created",
    )


@admin_portal_bp.patch("/teacher-assignments/<assignment_id>")
@limiter.limit("30 per minute")
@require_roles("admin")
@require_permission("can_manage_syllabus")
def update_teacher_assignment(assignment_id: str) -> tuple[Response, int]:
    payload = _parse(TeacherAssignmentUpdate)
    return success_response(
        _service().update_teacher_assignment(
            assignment_id,
            payload,
            str(g.current_user.id),
        ),
        message="Teacher assignment updated",
    )


@teacher_portal_bp.get("/dashboard")
@limiter.limit("60 per minute")
@require_roles("teacher")
def teacher_dashboard() -> tuple[Response, int]:
    return success_response(_service().teacher_dashboard(str(g.current_user.id)))


@teacher_portal_bp.get("/assignments")
@limiter.limit("60 per minute")
@require_roles("teacher")
def teacher_assignments() -> tuple[Response, int]:
    return success_response(_service().teacher_assignments(str(g.current_user.id)))


__all__ = ["admin_portal_bp", "teacher_portal_bp"]
