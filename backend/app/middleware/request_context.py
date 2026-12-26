"""Request ID correlation and structured HTTP access logging."""

from __future__ import annotations

import time
import uuid

import structlog
from flask import Flask, Response, g, request

logger = structlog.get_logger(__name__)


def register_middleware(app: Flask) -> None:
    @app.before_request
    def assign_request_context() -> None:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        g.request_id = request_id
        g.start_time = time.perf_counter()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.path,
        )

    @app.after_request
    def log_request(response: Response) -> Response:
        started_at: float = getattr(g, "start_time", time.perf_counter())
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        response.headers["X-Request-ID"] = getattr(g, "request_id", "")
        logger.info("http.request", status_code=response.status_code, duration_ms=duration_ms)
        structlog.contextvars.clear_contextvars()
        return response
