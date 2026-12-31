"""Validated admin and teacher portal payloads."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserInviteRequest(StrictModel):
    email: str = Field(
        min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    full_name: str = Field(min_length=1, max_length=255)
    role: Literal["student", "teacher"] = "student"


class UserUpdateRequest(StrictModel):
    role: Literal["student", "teacher", "admin"] | None = None
    is_active: bool | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=255)

    @model_validator(mode="after")
    def require_update(self) -> UserUpdateRequest:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("At least one user field must be provided")
        return self


class RolePermissionUpdate(StrictModel):
    can_approve_content: bool
    can_publish_content: bool
    can_manage_users: bool
    can_manage_syllabus: bool
    can_review_ai_lessons: bool


class PortalSettingsUpdate(StrictModel):
    lesson_generation_enabled: bool | None = None
    teacher_quiz_submission_enabled: bool | None = None

    @model_validator(mode="after")
    def require_setting(self) -> PortalSettingsUpdate:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("At least one setting must be provided")
        return self


class TeacherAssignmentCreate(StrictModel):
    teacher_id: str = Field(min_length=1, max_length=64)
    subject_id: str = Field(min_length=1, max_length=64)
    cohort: str = Field(default="default", min_length=1, max_length=64)
    role: Literal["primary", "secondary"] = "primary"
    academic_year: int = Field(ge=2000, le=2100)
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def validate_period(self) -> TeacherAssignmentCreate:
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("Assignment end date must be on or after its start date")
        return self


class TeacherAssignmentUpdate(StrictModel):
    role: Literal["primary", "secondary"] | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_update(self) -> TeacherAssignmentUpdate:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("At least one assignment field must be provided")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("Assignment end date must be on or after its start date")
        return self


__all__ = [
    "PortalSettingsUpdate",
    "RolePermissionUpdate",
    "TeacherAssignmentCreate",
    "TeacherAssignmentUpdate",
    "UserInviteRequest",
    "UserUpdateRequest",
]
