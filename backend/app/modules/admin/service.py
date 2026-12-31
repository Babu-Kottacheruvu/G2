"""Administrative directory, permissions, audit, settings and teacher assignment services."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import httpx
from sqlalchemy import func, or_, select

from app.common.errors import (
    ConflictError,
    ExternalServiceError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.admin.models import AdminAuditLog, PortalSetting
from app.modules.lessons.models import GeneratedLesson, LessonGenerationJob
from app.modules.official_syllabus.models import (
    OfficialNotification,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
)
from app.modules.quizzes.models import (
    AssessmentAttempt,
    AssessmentDefinition,
    AssessmentQuestionVersion,
)
from app.modules.scheduling.models import ScheduledClass, SyllabusSchedulePlan
from app.modules.users.models import User

DEFAULT_PORTAL_SETTINGS: dict[str, bool] = {
    "lesson_generation_enabled": True,
    "teacher_quiz_submission_enabled": True,
}
ROLE_PERMISSION_FIELDS = (
    "can_approve_content",
    "can_publish_content",
    "can_manage_users",
    "can_manage_syllabus",
    "can_review_ai_lessons",
)


class AdminPortalService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def dashboard(self) -> dict[str, Any]:
        user_count, active_users = self._user_counts()
        counts = {
            "users": user_count,
            "active_users": active_users,
            "notifications": self._count(OfficialNotification),
            "approved_syllabus_versions": self._count(
                OfficialSyllabusVersion,
                OfficialSyllabusVersion.status == "approved",
            ),
            "syllabus_topics": self._count(
                PublishedSyllabusNode,
                PublishedSyllabusNode.node_type == "topic",
            ),
            "scheduled_classes": self._count(ScheduledClass),
            "lessons_awaiting_review": self._count(
                GeneratedLesson,
                GeneratedLesson.workflow_state.in_(("GENERATED", "UNDER_REVIEW")),
            ),
            "lessons_published": self._count(
                GeneratedLesson, GeneratedLesson.workflow_state == "PUBLISHED"
            ),
            "generation_jobs_running": self._count(
                LessonGenerationJob, LessonGenerationJob.status.in_(("queued", "running"))
            ),
            "generation_jobs_failed": self._count(
                LessonGenerationJob, LessonGenerationJob.status == "failed"
            ),
            "questions_awaiting_review": self._count(
                AssessmentQuestionVersion,
                AssessmentQuestionVersion.verification_status == "pending_review",
            ),
            "assessments_awaiting_review": self._count(
                AssessmentDefinition,
                AssessmentDefinition.workflow_state == "UNDER_REVIEW",
            ),
            "published_assessments": self._count(
                AssessmentDefinition, AssessmentDefinition.workflow_state == "PUBLISHED"
            ),
            "completed_assessment_attempts": self._count(
                AssessmentAttempt, AssessmentAttempt.status.in_(("submitted", "expired"))
            ),
        }
        recent_activity = self._audit_rows(limit=8)
        return {
            "statistics": counts,
            "recent_activity": recent_activity,
            "content_status": {
                "lessons": self._group_count(GeneratedLesson, GeneratedLesson.workflow_state),
                "assessments": self._group_count(
                    AssessmentDefinition, AssessmentDefinition.workflow_state
                ),
                "generation_jobs": self._group_count(
                    LessonGenerationJob, LessonGenerationJob.status
                ),
            },
            "updated_at": datetime.now(UTC).isoformat(),
        }

    def list_users(
        self,
        *,
        query: str | None,
        role: str | None,
        active: bool | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        if db.engine.dialect.name == "postgresql":
            from app.db_models.identity import Profile, Role

            statement = select(Profile, Role.code).join(Role, Profile.role_id == Role.id)
            count_statement = select(func.count()).select_from(Profile).join(
                Role, Profile.role_id == Role.id
            )
            filters = []
            if query:
                pattern = f"%{query.strip()}%"
                filters.append(
                    or_(
                        Profile.email.ilike(pattern),
                        Profile.full_name.ilike(pattern),
                    )
                )
            if role:
                filters.append(Role.code == role)
            if active is not None:
                filters.append(Profile.is_active.is_(active))
            if filters:
                statement = statement.where(*filters)
                count_statement = count_statement.where(*filters)
            total = int(db.session.scalar(count_statement) or 0)
            rows = db.session.execute(
                statement.order_by(Profile.created_at.desc(), Profile.email)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            users = [
                {
                    "id": str(profile.id),
                    "email": profile.email,
                    "full_name": profile.full_name,
                    "role": role_code,
                    "is_active": profile.is_active,
                    "created_at": profile.created_at.isoformat(),
                }
                for profile, role_code in rows
            ]
        else:
            statement = select(User)
            count_statement = select(func.count()).select_from(User)
            filters = []
            if query:
                pattern = f"%{query.strip().lower()}%"
                filters.append(
                    or_(
                        func.lower(User.email).like(pattern),
                        func.lower(func.coalesce(User.full_name, "")).like(pattern),
                    )
                )
            if role:
                filters.append(User.role == role)
            if active is not None:
                filters.append(User.is_active.is_(active))
            if filters:
                statement = statement.where(*filters)
                count_statement = count_statement.where(*filters)
            total = int(db.session.scalar(count_statement) or 0)
            users = [
                {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role,
                    "is_active": user.is_active,
                    "created_at": user.created_at.isoformat(),
                }
                for user in db.session.scalars(
                    statement.order_by(User.created_at.desc(), User.email)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ]
        return {
            "users": users,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "pages": (total + page_size - 1) // page_size,
            },
        }

    def invite_user(self, payload: Any, actor_id: str) -> dict[str, Any]:
        if not (self.settings.supabase_url and self.settings.supabase_service_role_key):
            raise ExternalServiceError(
                "User invitations require server-side Supabase service-role configuration",
                code="user_invitation_unavailable",
                status_code=503,
            )
        try:
            response = httpx.post(
                f"{self.settings.supabase_url.rstrip('/')}/auth/v1/invite",
                headers={
                    "apikey": self.settings.supabase_service_role_key,
                    "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "email": payload.email.strip().lower(),
                    "data": {"full_name": payload.full_name.strip()},
                },
                timeout=15,
            )
        except httpx.RequestError as exc:
            raise ExternalServiceError(
                "Supabase could not be reached to invite this user",
                code="user_invitation_failed",
            ) from exc
        if response.is_error:
            raise ExternalServiceError(
                "Supabase rejected the user invitation",
                code="user_invitation_failed",
                details={"status": response.status_code},
            )
        try:
            auth_user = response.json()
        except ValueError as exc:
            raise ExternalServiceError(
                "Supabase returned an invalid invitation response",
                code="invalid_invitation_response",
            ) from exc
        user_id = auth_user.get("id")
        if not isinstance(user_id, str) or not user_id:
            raise ExternalServiceError(
                "Supabase invitation response did not include a user id",
                code="invalid_invitation_response",
            )
        if db.engine.dialect.name == "postgresql":
            from app.db_models.identity import Profile, Role
            from app.db_models.teaching import Teacher

            role = db.session.scalar(
                select(Role).where(Role.code == payload.role)
            )
            if role is None:
                raise ValidationError("Requested user role is not configured")
            profile = db.session.get(Profile, user_id)
            if profile is None:
                profile = Profile(
                    id=user_id,
                    role_id=role.id,
                    email=payload.email.strip().lower(),
                    full_name=payload.full_name.strip(),
                    is_active=True,
                )
                db.session.add(profile)
            else:
                profile.role_id = role.id
            if payload.role == "teacher" and db.session.get(Teacher, user_id) is None:
                db.session.add(Teacher(id=user_id))
            db.session.flush()
        self._audit(
            actor_id,
            "user.invited",
            "profile",
            user_id,
            new_values={"email": payload.email.lower(), "role": payload.role},
        )
        db.session.commit()
        return {
            "id": user_id,
            "email": payload.email.lower(),
            "full_name": payload.full_name.strip(),
            "role": payload.role,
            "is_active": True,
            "invitation_sent": True,
        }

    def update_user(self, user_id: str, payload: Any, actor_id: str) -> dict[str, Any]:
        if db.engine.dialect.name == "postgresql":
            from app.db_models.identity import Profile, Role
            from app.db_models.teaching import Teacher

            user = db.session.get(Profile, user_id)
            if user is None:
                raise NotFoundError("User not found")
            role = db.session.get(Role, user.role_id)
            old_values = {
                "role": role.code if role else None,
                "is_active": user.is_active,
                "full_name": user.full_name,
            }
            if payload.role is not None:
                target_role = db.session.scalar(
                    select(Role).where(Role.code == payload.role)
                )
                if target_role is None:
                    raise ValidationError("Requested user role is not configured")
                if role and role.code == "admin" and payload.role != "admin":
                    self._ensure_other_admin_remains(user_id)
                user.role_id = target_role.id
                if payload.role == "teacher" and db.session.get(Teacher, user_id) is None:
                    db.session.add(Teacher(id=user_id))
            if payload.is_active is not None:
                if not payload.is_active and role and role.code == "admin":
                    self._ensure_other_admin_remains(user_id)
                user.is_active = payload.is_active
            if payload.full_name is not None:
                user.full_name = payload.full_name.strip()
            db.session.flush()
            target_role = db.session.get(Role, user.role_id)
            result = {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role": target_role.code if target_role else None,
                "is_active": user.is_active,
                "created_at": user.created_at.isoformat(),
            }
        else:
            user = db.session.get(User, int(user_id)) if user_id.isdigit() else None
            if user is None:
                raise NotFoundError("User not found")
            old_values = {
                "role": user.role,
                "is_active": user.is_active,
                "full_name": user.full_name,
            }
            if payload.role is not None:
                if user.role == "admin" and payload.role != "admin":
                    self._ensure_other_admin_remains(user_id)
                user.role = payload.role
            if payload.is_active is not None:
                if not payload.is_active and user.role == "admin":
                    self._ensure_other_admin_remains(user_id)
                user.is_active = payload.is_active
            if payload.full_name is not None:
                user.full_name = payload.full_name.strip()
            result = {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role,
                "is_active": user.is_active,
                "created_at": user.created_at.isoformat(),
            }
        self._audit(actor_id, "user.updated", "profile", user_id, old_values, result)
        db.session.commit()
        return result

    def list_roles(self) -> dict[str, Any]:
        if db.engine.dialect.name != "postgresql":
            from app.modules.users.models import PERMISSION_KEYS, VALID_ROLES, permissions_for_role

            return {
                "roles": [
                    {
                        "id": role,
                        "code": role,
                        "name": role.title(),
                        "permissions": permissions_for_role(role),
                        "editable": role != "admin",
                    }
                    for role in sorted(VALID_ROLES)
                ],
                "permission_keys": list(PERMISSION_KEYS),
            }
        from app.db_models.identity import Role

        roles = db.session.scalars(select(Role).order_by(Role.code))
        return {
            "roles": [
                {
                    "id": str(role.id),
                    "code": role.code,
                    "name": role.name,
                    "description": role.description,
                    "permissions": {
                        key: bool(getattr(role, key)) for key in ROLE_PERMISSION_FIELDS
                    },
                    "editable": role.code != "admin",
                }
                for role in roles
            ],
            "permission_keys": list(ROLE_PERMISSION_FIELDS),
        }

    def update_role_permissions(
        self, role_id: str, permissions: dict[str, bool], actor_id: str
    ) -> dict[str, Any]:
        if db.engine.dialect.name != "postgresql":
            raise ConflictError(
                "Role permissions are stored in Supabase and are unavailable in SQLite mode"
            )
        from app.db_models.identity import Role

        role = db.session.get(Role, role_id)
        if role is None:
            raise NotFoundError("Role not found")
        if role.code == "admin":
            raise ForbiddenError("The administrator role permissions cannot be changed here")
        old_values = {key: bool(getattr(role, key)) for key in ROLE_PERMISSION_FIELDS}
        for key in ROLE_PERMISSION_FIELDS:
            setattr(role, key, permissions[key])
        new_values = {key: bool(getattr(role, key)) for key in ROLE_PERMISSION_FIELDS}
        self._audit(actor_id, "role.permissions_updated", "role", role_id, old_values, new_values)
        db.session.commit()
        return {
            "id": str(role.id),
            "code": role.code,
            "name": role.name,
            "permissions": new_values,
        }

    def get_settings(self) -> dict[str, Any]:
        values = dict(DEFAULT_PORTAL_SETTINGS)
        rows = db.session.scalars(select(PortalSetting))
        for row in rows:
            if row.key in values and isinstance(row.value, bool):
                values[row.key] = row.value
        return {"settings": values}

    def update_settings(self, updates: dict[str, bool], actor_id: str) -> dict[str, Any]:
        allowed = set(DEFAULT_PORTAL_SETTINGS)
        if set(updates) - allowed:
            raise ValidationError("One or more application settings are not configurable")
        old_values = self.get_settings()["settings"]
        for key, value in updates.items():
            row = db.session.get(PortalSetting, key)
            if row is None:
                db.session.add(PortalSetting(key=key, value=value, updated_by=actor_id))
            else:
                row.value = value
                row.updated_by = actor_id
                row.updated_at = datetime.now(UTC)
        new_values = {**old_values, **updates}
        self._audit(actor_id, "settings.updated", "portal_settings", None, old_values, new_values)
        db.session.commit()
        return {"settings": new_values}

    def list_audit_logs(
        self, *, page: int, page_size: int, action: str | None
    ) -> dict[str, Any]:
        statement = select(AdminAuditLog)
        count_statement = select(func.count()).select_from(AdminAuditLog)
        if action:
            statement = statement.where(AdminAuditLog.action == action)
            count_statement = count_statement.where(AdminAuditLog.action == action)
        total = int(db.session.scalar(count_statement) or 0)
        logs = self._audit_rows(
            page=page,
            page_size=page_size,
            action=action,
        )
        return {
            "logs": logs,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "pages": (total + page_size - 1) // page_size,
            },
        }

    def list_teacher_assignments(self) -> dict[str, Any]:
        self._require_postgresql_assignments()
        from app.db_models.identity import Profile
        from app.db_models.syllabus import Subject
        from app.db_models.teaching import TeacherAssignment

        rows = db.session.execute(
            select(TeacherAssignment, Profile.full_name, Profile.email, Subject.name)
            .join(Profile, Profile.id == TeacherAssignment.teacher_id)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .order_by(TeacherAssignment.is_active.desc(), Profile.full_name, Subject.name)
        )
        return {"assignments": [self._serialize_assignment(*row) for row in rows]}

    def create_teacher_assignment(self, payload: Any, actor_id: str) -> dict[str, Any]:
        self._require_postgresql_assignments()
        from app.db_models.identity import Profile, Role
        from app.db_models.syllabus import Subject
        from app.db_models.teaching import Teacher, TeacherAssignment

        teacher = db.session.get(Teacher, payload.teacher_id)
        profile = db.session.get(Profile, payload.teacher_id)
        role = db.session.get(Role, profile.role_id) if profile else None
        if teacher is None or profile is None or not profile.is_active or role is None:
            raise ValidationError("Teacher must be an active teacher profile")
        if role.code != "teacher" or teacher.status != "active":
            raise ValidationError("Assignments can only be made to active teacher accounts")
        subject = db.session.get(Subject, payload.subject_id)
        if subject is None or not subject.is_active:
            raise ValidationError("Subject must exist and be active")
        start = payload.starts_on or date.min
        end = payload.ends_on or date.max
        overlapping = db.session.scalar(
            select(TeacherAssignment).where(
                TeacherAssignment.teacher_id == payload.teacher_id,
                TeacherAssignment.subject_id == payload.subject_id,
                TeacherAssignment.cohort == payload.cohort,
                TeacherAssignment.is_active.is_(True),
                TeacherAssignment.academic_year == payload.academic_year,
                (TeacherAssignment.starts_on.is_(None) | (TeacherAssignment.starts_on <= end)),
                (TeacherAssignment.ends_on.is_(None) | (TeacherAssignment.ends_on >= start)),
            )
        )
        if overlapping is not None:
            raise ConflictError("This teacher already has an overlapping assignment")
        assignment = TeacherAssignment(
            teacher_id=payload.teacher_id,
            subject_id=payload.subject_id,
            cohort=payload.cohort,
            role=payload.role,
            academic_year=payload.academic_year,
            starts_on=payload.starts_on,
            ends_on=payload.ends_on,
            is_active=True,
            assigned_by=actor_id,
        )
        db.session.add(assignment)
        db.session.flush()
        result = self._serialize_assignment(
            assignment, profile.full_name, profile.email, subject.name
        )
        self._audit(
            actor_id,
            "teacher_assignment.created",
            "teacher_assignment",
            str(assignment.id),
            new_values=result,
        )
        db.session.commit()
        return result

    def update_teacher_assignment(
        self, assignment_id: str, payload: Any, actor_id: str
    ) -> dict[str, Any]:
        self._require_postgresql_assignments()
        from app.db_models.identity import Profile
        from app.db_models.syllabus import Subject
        from app.db_models.teaching import TeacherAssignment

        assignment = db.session.get(TeacherAssignment, assignment_id)
        if assignment is None:
            raise NotFoundError("Teacher assignment not found")
        old_values = self._assignment_values(assignment)
        for field in ("role", "starts_on", "ends_on", "is_active"):
            value = getattr(payload, field)
            if value is not None:
                setattr(assignment, field, value)
        profile = db.session.get(Profile, assignment.teacher_id)
        subject = db.session.get(Subject, assignment.subject_id)
        result = self._serialize_assignment(
            assignment,
            profile.full_name if profile else None,
            profile.email if profile else None,
            subject.name if subject else None,
        )
        self._audit(
            actor_id,
            "teacher_assignment.updated",
            "teacher_assignment",
            assignment_id,
            old_values,
            result,
        )
        db.session.commit()
        return result

    def teacher_dashboard(self, actor_id: str) -> dict[str, Any]:
        self._require_postgresql_assignments()
        from app.db_models.syllabus import Subject
        from app.db_models.teaching import TeacherAssignment

        today = date.today()
        subject_rows = db.session.execute(
            select(TeacherAssignment, Subject.name)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .where(
                TeacherAssignment.teacher_id == actor_id,
                TeacherAssignment.is_active.is_(True),
                (TeacherAssignment.starts_on.is_(None) | (TeacherAssignment.starts_on <= today)),
                (TeacherAssignment.ends_on.is_(None) | (TeacherAssignment.ends_on >= today)),
            )
            .order_by(Subject.name)
        ).all()
        assignments = [
            self._serialize_assignment(row[0], None, None, row[1])
            for row in subject_rows
        ]
        subject_ids = list({str(row[0].subject_id) for row in subject_rows})
        if not subject_ids:
            return {
                "assignments": [],
                "workload": {
                    "assigned_subjects": 0,
                    "scheduled_classes": 0,
                    "lessons_awaiting_review": 0,
                    "lessons_published": 0,
                    "generation_jobs": 0,
                },
                "upcoming_classes": [],
                "recent_lessons": [],
            }
        plan = db.session.scalar(
            select(SyllabusSchedulePlan).where(
                SyllabusSchedulePlan.is_current.is_(True),
                SyllabusSchedulePlan.status == "published",
                SyllabusSchedulePlan.learning_path == "group2",
                SyllabusSchedulePlan.cohort == "default",
            )
        )
        schedule_query = select(ScheduledClass).where(
            ScheduledClass.subject_id.in_(subject_ids),
            ScheduledClass.status.notin_(("cancelled", "draft")),
            ScheduledClass.scheduled_date >= today,
        )
        if plan:
            schedule_query = schedule_query.where(ScheduledClass.schedule_plan_id == plan.id)
        upcoming = list(
            db.session.scalars(
                schedule_query.order_by(
                    ScheduledClass.scheduled_date,
                    ScheduledClass.start_time,
                ).limit(8)
            )
        )
        lessons = list(
            db.session.scalars(
                select(GeneratedLesson)
                .where(GeneratedLesson.subject_id.in_(subject_ids))
                .order_by(GeneratedLesson.updated_at.desc())
                .limit(8)
            )
        )
        return {
            "assignments": assignments,
            "workload": {
                "assigned_subjects": len(subject_ids),
                "scheduled_classes": int(
                    db.session.scalar(
                        select(func.count()).select_from(ScheduledClass).where(
                            ScheduledClass.subject_id.in_(subject_ids),
                            ScheduledClass.status.notin_(("cancelled", "draft")),
                        )
                    )
                    or 0
                ),
                "lessons_awaiting_review": self._count(
                    GeneratedLesson,
                    GeneratedLesson.subject_id.in_(subject_ids),
                    GeneratedLesson.workflow_state.in_(("GENERATED", "NEEDS_REVISION")),
                ),
                "lessons_published": self._count(
                    GeneratedLesson,
                    GeneratedLesson.subject_id.in_(subject_ids),
                    GeneratedLesson.workflow_state == "PUBLISHED",
                ),
                "generation_jobs": self._count(
                    LessonGenerationJob,
                    LessonGenerationJob.created_by == actor_id,
                    LessonGenerationJob.status.in_(("queued", "running")),
                ),
            },
            "upcoming_classes": [
                {
                    "id": str(entry.id),
                    "title": entry.title,
                    "topic_id": str(entry.syllabus_topic_id) if entry.syllabus_topic_id else None,
                    "subject_id": str(entry.subject_id) if entry.subject_id else None,
                    "scheduled_date": entry.scheduled_date.isoformat(),
                    "duration_minutes": entry.duration_minutes,
                    "status": entry.status,
                }
                for entry in upcoming
            ],
            "recent_lessons": [
                {
                    "id": str(lesson.id),
                    "topic_id": str(lesson.topic_id),
                    "workflow_state": lesson.workflow_state,
                    "version_number": lesson.version_number,
                    "updated_at": lesson.updated_at.isoformat(),
                }
                for lesson in lessons
            ],
        }

    def teacher_assignments(self, actor_id: str) -> dict[str, Any]:
        self._require_postgresql_assignments()
        from app.db_models.syllabus import Subject
        from app.db_models.teaching import TeacherAssignment

        today = date.today()
        rows = db.session.execute(
            select(TeacherAssignment, Subject.name)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .where(
                TeacherAssignment.teacher_id == actor_id,
                TeacherAssignment.is_active.is_(True),
                (TeacherAssignment.starts_on.is_(None) | (TeacherAssignment.starts_on <= today)),
                (TeacherAssignment.ends_on.is_(None) | (TeacherAssignment.ends_on >= today)),
            )
            .order_by(Subject.name)
        )
        return {
            "assignments": [
                self._serialize_assignment(assignment, None, None, subject_name)
                for assignment, subject_name in rows
            ]
        }

    def assert_teacher_topic_access(
        self,
        actor_id: str,
        *,
        syllabus_version_id: str,
        topic_id: str,
        subject_id: str,
    ) -> None:
        self._require_postgresql_assignments()
        from app.db_models.teaching import TeacherAssignment

        today = date.today()
        assignment_exists = db.session.scalar(
            select(TeacherAssignment.id).where(
                TeacherAssignment.teacher_id == actor_id,
                TeacherAssignment.subject_id == subject_id,
                TeacherAssignment.is_active.is_(True),
                (TeacherAssignment.starts_on.is_(None) | (TeacherAssignment.starts_on <= today)),
                (TeacherAssignment.ends_on.is_(None) | (TeacherAssignment.ends_on >= today)),
            )
        )
        if assignment_exists is None:
            raise ForbiddenError("You are not assigned to this subject")
        version = db.session.get(OfficialSyllabusVersion, syllabus_version_id)
        if (
            version is None
            or version.status != "approved"
            or not version.is_current
        ):
            raise ValidationError("Teacher quizzes must use the active approved syllabus version")
        topic = db.session.get(PublishedSyllabusNode, topic_id)
        if (
            topic is None
            or str(topic.version_id) != syllabus_version_id
            or topic.node_type != "topic"
        ):
            raise ValidationError("The selected quiz topic is not in the active syllabus version")
        node_by_id = {
            str(node.id): node
            for node in db.session.scalars(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.version_id == syllabus_version_id
                )
            )
        }
        parent_id = str(topic.parent_id) if topic.parent_id else None
        while parent_id:
            parent = node_by_id.get(parent_id)
            if parent is None:
                break
            if parent.node_type == "subject":
                if str(parent.id) != subject_id:
                    raise ValidationError("The selected topic does not belong to this subject")
                return
            parent_id = str(parent.parent_id) if parent.parent_id else None
        raise ValidationError("The selected topic has no subject in the approved syllabus")

    @staticmethod
    def _require_postgresql_assignments() -> None:
        if db.engine.dialect.name != "postgresql":
            raise ConflictError(
                "Teacher profiles and assignments require the configured PostgreSQL database"
            )

    @staticmethod
    def _serialize_assignment(
        assignment: Any,
        teacher_name: str | None,
        teacher_email: str | None,
        subject_name: str | None,
    ) -> dict[str, Any]:
        return {
            "id": str(assignment.id),
            "teacher_id": str(assignment.teacher_id),
            "teacher_name": teacher_name,
            "teacher_email": teacher_email,
            "subject_id": str(assignment.subject_id),
            "subject_name": subject_name,
            "cohort": assignment.cohort,
            "role": assignment.role,
            "academic_year": assignment.academic_year,
            "starts_on": assignment.starts_on.isoformat() if assignment.starts_on else None,
            "ends_on": assignment.ends_on.isoformat() if assignment.ends_on else None,
            "is_active": assignment.is_active,
        }

    @staticmethod
    def _assignment_values(assignment: Any) -> dict[str, Any]:
        return {
            "role": assignment.role,
            "starts_on": assignment.starts_on.isoformat() if assignment.starts_on else None,
            "ends_on": assignment.ends_on.isoformat() if assignment.ends_on else None,
            "is_active": assignment.is_active,
        }

    @staticmethod
    def _count(model: type[Any], *conditions: Any) -> int:
        statement = select(func.count()).select_from(model)
        if conditions:
            statement = statement.where(*conditions)
        return int(db.session.scalar(statement) or 0)

    @staticmethod
    def _group_count(model: type[Any], column: Any) -> dict[str, int]:
        return {
            str(state): int(count)
            for state, count in db.session.execute(
                select(column, func.count()).select_from(model).group_by(column)
            )
        }

    @staticmethod
    def _user_counts() -> tuple[int, int]:
        if db.engine.dialect.name == "postgresql":
            from app.db_models.identity import Profile

            total = int(db.session.scalar(select(func.count()).select_from(Profile)) or 0)
            active = int(
                db.session.scalar(
                    select(func.count()).select_from(Profile).where(
                        Profile.is_active.is_(True), Profile.deleted_at.is_(None)
                    )
                )
                or 0
            )
            return total, active
        return (
            int(db.session.scalar(select(func.count()).select_from(User)) or 0),
            int(
                db.session.scalar(
                    select(func.count()).select_from(User).where(User.is_active.is_(True))
                )
                or 0
            ),
        )

    @staticmethod
    def _ensure_other_admin_remains(user_id: str) -> None:
        if db.engine.dialect.name == "postgresql":
            from app.db_models.identity import Profile, Role

            admins = int(
                db.session.scalar(
                    select(func.count())
                    .select_from(Profile)
                    .join(Role, Profile.role_id == Role.id)
                    .where(
                        Role.code == "admin",
                        Profile.is_active.is_(True),
                        Profile.deleted_at.is_(None),
                        Profile.id != user_id,
                    )
                )
                or 0
            )
        else:
            admins = int(
                db.session.scalar(
                    select(func.count())
                    .select_from(User)
                    .where(
                        User.role == "admin",
                        User.is_active.is_(True),
                        User.id != (int(user_id) if user_id.isdigit() else -1),
                    )
                )
                or 0
            )
        if admins < 1:
            raise ConflictError("At least one active administrator must remain")

    @staticmethod
    def _audit(
        actor_id: str,
        action: str,
        entity_type: str,
        entity_id: str | None,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
    ) -> None:
        db.session.add(
            AdminAuditLog(
                actor_id=actor_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                old_values=old_values,
                new_values=new_values,
            )
        )

    @staticmethod
    def _audit_rows(
        *,
        limit: int | None = None,
        page: int = 1,
        page_size: int | None = None,
        action: str | None = None,
    ) -> list[dict[str, Any]]:
        statement = select(AdminAuditLog)
        if action:
            statement = statement.where(AdminAuditLog.action == action)
        statement = statement.order_by(AdminAuditLog.occurred_at.desc())
        if page_size is not None:
            statement = statement.offset((page - 1) * page_size).limit(page_size)
        elif limit is not None:
            statement = statement.limit(limit)
        return [
            {
                "id": str(item.id),
                "actor_id": str(item.actor_id) if item.actor_id else None,
                "action": item.action,
                "entity_type": item.entity_type,
                "entity_id": str(item.entity_id) if item.entity_id else None,
                "old_values": item.old_values,
                "new_values": item.new_values,
                "occurred_at": item.occurred_at.isoformat(),
            }
            for item in db.session.scalars(statement)
        ]


__all__ = ["AdminPortalService", "DEFAULT_PORTAL_SETTINGS"]
