"""API v1 blueprint aggregation."""

from __future__ import annotations

from flask import Blueprint, Flask

from app.api import health
from app.modules.admin import routes as admin_routes
from app.modules.auth import routes as auth_routes
from app.modules.current_affairs import routes as current_affairs_routes
from app.modules.doubt_assistant import routes as doubt_routes
from app.modules.lessons import routes as lesson_routes
from app.modules.official_syllabus import routes as official_syllabus_routes
from app.modules.quizzes import routes as quiz_routes
from app.modules.revision import routes as revision_routes
from app.modules.scheduling import routes as scheduling_routes

api_v1_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")

api_v1_bp.register_blueprint(health.health_bp, url_prefix="/health")
api_v1_bp.register_blueprint(auth_routes.auth_bp, url_prefix="/auth")
api_v1_bp.register_blueprint(admin_routes.admin_portal_bp, url_prefix="/admin/portal")
api_v1_bp.register_blueprint(admin_routes.teacher_portal_bp, url_prefix="/teacher/portal")
api_v1_bp.register_blueprint(
    official_syllabus_routes.admin_notifications_bp, url_prefix="/admin/notifications"
)
api_v1_bp.register_blueprint(official_syllabus_routes.syllabus_bp, url_prefix="/syllabus")
api_v1_bp.register_blueprint(scheduling_routes.admin_teachers_bp, url_prefix="/admin/teachers")
api_v1_bp.register_blueprint(scheduling_routes.admin_scheduling_bp, url_prefix="/admin/scheduling")
api_v1_bp.register_blueprint(scheduling_routes.student_scheduling_bp, url_prefix="/scheduling")
api_v1_bp.register_blueprint(lesson_routes.admin_lessons_bp, url_prefix="/admin/lessons")
api_v1_bp.register_blueprint(lesson_routes.student_lessons_bp, url_prefix="/lessons")
api_v1_bp.register_blueprint(quiz_routes.admin_question_bank_bp, url_prefix="/admin/question-bank")
api_v1_bp.register_blueprint(quiz_routes.admin_assessments_bp, url_prefix="/admin/assessments")
api_v1_bp.register_blueprint(quiz_routes.teacher_quizzes_bp, url_prefix="/teacher/portal")
api_v1_bp.register_blueprint(quiz_routes.student_assessments_bp, url_prefix="/assessments")
api_v1_bp.register_blueprint(revision_routes.student_learning_bp, url_prefix="/learning")
api_v1_bp.register_blueprint(doubt_routes.doubt_bp, url_prefix="/doubt")
api_v1_bp.register_blueprint(doubt_routes.admin_doubt_bp, url_prefix="/admin/doubt")
api_v1_bp.register_blueprint(
    current_affairs_routes.student_current_affairs_bp,
    url_prefix="/current-affairs",
)
api_v1_bp.register_blueprint(
    current_affairs_routes.admin_current_affairs_bp,
    url_prefix="/admin/current-affairs",
)


def register_api(app: Flask) -> None:
    app.register_blueprint(api_v1_bp)
