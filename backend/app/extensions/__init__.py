"""Flask extension instances and initializers."""

from __future__ import annotations

from flask import Flask

from app.extensions import database
from app.extensions import limiter as limiter_ext
from app.extensions import logging as logging_ext
from app.extensions.migrate import migrate as migrate_ext


def init_extensions(app: Flask) -> None:
    database.init_app(app)
    migrate_ext.init_app(app, database.db)
    logging_ext.configure_logging(app)
    limiter_ext.init_app(app)
