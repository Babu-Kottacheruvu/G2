"""Uniform JSON response helpers."""

from __future__ import annotations

from typing import Any

from flask import Response, g, jsonify


def success_response(
    data: Any = None,
    *,
    message: str | None = None,
    status_code: int = 200,
    meta: dict[str, Any] | None = None,
) -> tuple[Response, int]:
    payload: dict[str, Any] = {"data": data}
    if message is not None:
        payload["message"] = message
    if meta is not None:
        payload["meta"] = meta
    payload["request_id"] = getattr(g, "request_id", None)
    return jsonify(payload), status_code
