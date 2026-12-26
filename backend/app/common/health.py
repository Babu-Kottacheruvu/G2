"""Health-check service functions."""

from __future__ import annotations

import structlog
from sqlalchemy import text

from app.extensions.database import db

logger = structlog.get_logger(__name__)


def check_database() -> bool:
    """Return True when the primary database accepts a simple query."""
    try:
        db.session.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - health check must report degraded state, not crash
        logger.exception("health.database_unavailable")
        return False
