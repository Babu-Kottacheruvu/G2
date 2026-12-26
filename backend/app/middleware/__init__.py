"""Flask middleware."""

from app.middleware.request_context import register_middleware

__all__ = ["register_middleware"]
