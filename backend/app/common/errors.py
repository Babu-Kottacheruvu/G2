"""Centralized application error hierarchy and Flask exception handlers."""

from __future__ import annotations

from typing import Any

import structlog
from flask import Flask, Response, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

logger = structlog.get_logger(__name__)


class AppError(Exception):
    """Base class for expected, client-facing API errors."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            error["details"] = self.details
        return {"error": error, "request_id": getattr(g, "request_id", None)}


class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


class TooManyRequestsError(AppError):
    status_code = 429
    code = "rate_limit_exceeded"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class ExternalServiceError(AppError):
    status_code = 502
    code = "external_service_error"


def register_exception_handlers(app: Flask) -> None:
    """Register uniform JSON error responses for all exception categories."""

    @app.errorhandler(AppError)
    def handle_app_error(error: AppError) -> tuple[Response, int]:
        logger.warning(
            "api.error",
            code=error.code,
            status=error.status_code,
            message=error.message,
            path=request.path,
        )
        return jsonify(error.to_dict()), error.status_code

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException) -> tuple[Response, int]:
        status = error.code or 500
        code = "not_found" if status == 404 else error.name.lower().replace(" ", "_")
        payload = {
            "error": {"code": code, "message": error.description or error.name},
            "request_id": getattr(g, "request_id", None),
        }
        return jsonify(payload), status

    @app.errorhandler(SQLAlchemyError)
    def handle_database_error(error: SQLAlchemyError) -> tuple[Response, int]:
        logger.exception("database.error", path=request.path)
        payload = {
            "error": {"code": "database_error", "message": "A database error occurred"},
            "request_id": getattr(g, "request_id", None),
        }
        return jsonify(payload), 500

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception) -> tuple[Response, int]:
        logger.exception("unhandled.error", error_type=type(error).__name__, path=request.path)
        payload = {
            "error": {"code": "internal_error", "message": "An unexpected error occurred"},
            "request_id": getattr(g, "request_id", None),
        }
        return jsonify(payload), 500
