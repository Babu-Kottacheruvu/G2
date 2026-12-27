"""Syllabus-aware deterministic scheduling and student calendar."""

from app.modules.scheduling.algorithm import SchedulingResult, TopicCandidate, plan_schedule
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
    SyllabusTopicDependency,
)
from app.modules.scheduling.service import SchedulingService

__all__ = [
    "ScheduledClass",
    "SchedulingResult",
    "StudentScheduleProgress",
    "SyllabusSchedulePlan",
    "SyllabusTopicDependency",
    "SchedulingService",
    "TopicCandidate",
    "plan_schedule",
]
