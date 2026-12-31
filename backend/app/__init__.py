"""Application factory for Group2 Academy AI API."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from flask import Flask
from flask_cors import CORS

from app.api import register_api
from app.common.errors import register_exception_handlers
from app.config.settings import Settings, get_settings
from app.extensions import init_extensions
from app.extensions.database import db
from app.extensions.limiter import limiter
from app.middleware import register_middleware
from app.modules.admin.service import AdminPortalService
from app.modules.auth.models import (  # noqa: F401
    AuthAccount,
    AuthActionToken,
    AuthLoginChallenge,
    AuthSession,
)
from app.modules.auth.service import AuthService
from app.modules.current_affairs import models as current_affairs_models  # noqa: F401
from app.modules.current_affairs.service import CurrentAffairsService
from app.modules.doubt_assistant import models as doubt_assistant_models  # noqa: F401
from app.modules.doubt_assistant.service import DoubtAssistantService
from app.modules.lessons.service import LessonGenerationService
from app.modules.official_syllabus import NotificationExtractionService
from app.modules.quizzes.service import AssessmentService
from app.modules.revision.service import StudentLearningService
from app.modules.scheduling import SchedulingService
from app.modules.users import UserRepository, UserService
from app.modules.users.models import User  # noqa: F401 - register model with SQLAlchemy metadata


def _register_models_for_dialect(database_url: str) -> None:
    """Map canonical ORM classes on PostgreSQL without affecting SQLite dev metadata."""
    if database_url.startswith(("postgresql://", "postgresql+psycopg://")):
        from app.db_models import register_canonical_models

        register_canonical_models()


def create_app(settings: Settings | None = None) -> Flask:
    """Build and configure a Flask application instance."""
    settings = settings or get_settings()
    _register_models_for_dialect(settings.effective_database_url)

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        APP_NAME=settings.app_name,
        SECRET_KEY=settings.secret_key,
        DEBUG=settings.flask_debug if settings.flask_env == "development" else False,
        TESTING=settings.is_testing,
        SQLALCHEMY_DATABASE_URI=settings.effective_database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        CORS_ORIGINS=settings.cors_origins,
        LOG_LEVEL=settings.log_level,
        LOG_FORMAT=settings.log_format,
        SETTINGS=settings,
        MAX_CONTENT_LENGTH=settings.max_upload_bytes + 1024 * 1024,
        RATELIMIT_DEFAULT="200 per hour",
        RATELIMIT_STORAGE_URI="memory://",
        RATELIMIT_HEADERS_ENABLED=True,
    )

    CORS(app, resources={r"/api/*": {"origins": settings.cors_origins}})
    init_extensions(app)
    register_middleware(app)
    register_exception_handlers(app)

    # Composition root: explicit dependency injection of services.
    app.extensions["user_service"] = UserService(UserRepository(db.session))
    app.extensions["auth_service"] = AuthService(
        settings,
        app.extensions["user_service"],
    )
    app.extensions["admin_portal_service"] = AdminPortalService(settings)
    app.extensions["notification_extraction_service"] = NotificationExtractionService(settings)
    app.extensions["scheduling_service"] = SchedulingService()
    app.extensions["lesson_generation_service"] = LessonGenerationService(settings)
    app.extensions["assessment_service"] = AssessmentService(settings)
    app.extensions["student_learning_service"] = StudentLearningService(settings)
    app.extensions["current_affairs_service"] = CurrentAffairsService(settings)
    app.extensions["doubt_assistant_service"] = DoubtAssistantService(settings)
    app.extensions["lesson_generation_executor"] = ThreadPoolExecutor(
        max_workers=settings.lesson_generation_max_workers,
        thread_name_prefix="lesson-generation",
    )

    register_api(app)
    # Expose limiter for blueprint decorators (already initialized by init_extensions).
    app.extensions.setdefault("limiter", limiter)
    return app
