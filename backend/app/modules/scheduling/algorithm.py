"""Deterministic, dependency-aware syllabus planner with explicit infeasibility reports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

COMPLEXITY_RANK = {"hard": 0, "medium": 1, "easy": 2}
REVISION_ACTIVITIES = (
    ("revision", "Full syllabus recap", 60),
    ("revision", "Subject-wise weak-area revision", 60),
    ("revision", "Topic quiz and fact recall", 60),
    ("mock_test", "Full-length mock test", 180),
    ("revision", "Final quick revision", 45),
)


@dataclass(frozen=True)
class TopicCandidate:
    id: str
    subject_id: str
    subject_name: str
    title: str
    duration_minutes: int
    complexity: str = "medium"
    importance: float = 0
    display_order: int = 0
    dependencies: tuple[str, ...] = ()
    teacher_persona_id: str | None = None


@dataclass(frozen=True)
class SchedulingResult:
    entries: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    available_teaching_days: int
    required_topic_count: int
    scheduled_topic_count: int
    unscheduled_topic_ids: list[str]
    revision_dates: list[str]

    @property
    def feasible(self) -> bool:
        return not self.conflicts and not self.unscheduled_topic_ids

    def to_dict(self) -> dict[str, Any]:
        return {
            "feasible": self.feasible,
            "entries": self.entries,
            "conflicts": self.conflicts,
            "available_teaching_days": self.available_teaching_days,
            "required_topic_count": self.required_topic_count,
            "scheduled_topic_count": self.scheduled_topic_count,
            "unscheduled_topic_ids": self.unscheduled_topic_ids,
            "revision_dates": self.revision_dates,
        }


def _date_range(start: date, end: date) -> list[date]:
    if end < start:
        return []
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def _topic_order(
    topics: list[TopicCandidate],
    subject_priorities: dict[str, float],
) -> tuple[list[TopicCandidate], list[dict[str, Any]]]:
    by_id = {topic.id: topic for topic in topics}
    conflicts: list[dict[str, Any]] = []
    unknown_dependencies = sorted(
        {
            dependency
            for topic in topics
            for dependency in topic.dependencies
            if dependency not in by_id
        }
    )
    if unknown_dependencies:
        conflicts.append(
            {
                "code": "unknown_dependency",
                "message": "A prerequisite references a topic outside the active syllabus.",
                "topic_ids": unknown_dependencies,
            }
        )
        return [], conflicts

    remaining = set(by_id)
    completed: set[str] = set()
    counts: dict[str, int] = {}
    ordered: list[TopicCandidate] = []
    while remaining:
        ready = [
            by_id[topic_id]
            for topic_id in remaining
            if set(by_id[topic_id].dependencies) <= completed
        ]
        if not ready:
            conflicts.append(
                {
                    "code": "dependency_cycle",
                    "message": (
                        "Topic prerequisites contain a cycle; resolve the listed dependencies."
                    ),
                    "topic_ids": sorted(remaining),
                }
            )
            return ordered, conflicts

        def priority(topic: TopicCandidate) -> tuple[float, int, int, float, int, str]:
            weight = max(0.25, float(subject_priorities.get(topic.subject_id, 1)))
            return (
                counts.get(topic.subject_id, 0) / weight,
                COMPLEXITY_RANK.get(topic.complexity, 1),
                -topic.duration_minutes,
                -topic.importance,
                topic.display_order,
                topic.id,
            )

        selected = min(ready, key=priority)
        ordered.append(selected)
        remaining.remove(selected.id)
        completed.add(selected.id)
        counts[selected.subject_id] = counts.get(selected.subject_id, 0) + 1
    return ordered, conflicts


def plan_schedule(
    topics: list[TopicCandidate],
    *,
    learning_start_date: date,
    exam_date: date,
    learning_path: str = "group2",
    cohort: str = "default",
    subject_priorities: dict[str, float] | None = None,
    unavailable_dates: set[date] | None = None,
) -> SchedulingResult:
    """Plan every topic before the five-day revision window or return explicit conflicts."""
    priorities = subject_priorities or {}
    unavailable = unavailable_dates or set()
    teaching_cutoff = exam_date - timedelta(days=6)
    all_teaching_dates = _date_range(learning_start_date, teaching_cutoff)
    teaching_dates = [day for day in all_teaching_dates if day not in unavailable]
    revision_dates = _date_range(exam_date - timedelta(days=5), exam_date - timedelta(days=1))
    ordered, conflicts = _topic_order(topics, priorities)
    entries: list[dict[str, Any]] = []

    if not topics:
        conflicts.append(
            {
                "code": "empty_syllabus",
                "message": "The active syllabus contains no schedulable topics.",
                "topic_ids": [],
            }
        )
    if len(revision_dates) != 5:
        conflicts.append(
            {
                "code": "insufficient_revision_window",
                "message": "The exam date must leave five complete calendar days for revision.",
                "required_days": 5,
                "available_days": len(revision_dates),
            }
        )
    blocked_revision_dates = sorted(day for day in revision_dates if day in unavailable)
    if blocked_revision_dates:
        conflicts.append(
            {
                "code": "revision_window_conflict",
                "message": (
                    "Existing classes conflict with the reserved revision and mock-test window."
                ),
                "dates": [day.isoformat() for day in blocked_revision_dates],
            }
        )

    if len(ordered) > len(teaching_dates):
        conflicts.append(
            {
                "code": "insufficient_time",
                "message": "There are fewer available teaching days than required syllabus topics.",
                "required_topics": len(topics),
                "available_teaching_days": len(teaching_dates),
                "unscheduled_topic_ids": [topic.id for topic in ordered[len(teaching_dates) :]],
            }
        )

    scheduled_topics = ordered[: len(teaching_dates)]
    for topic, scheduled_date in zip(scheduled_topics, teaching_dates, strict=False):
        entries.append(
            {
                "activity_type": "topic",
                "title": topic.title,
                "topic_id": topic.id,
                "subject_id": topic.subject_id,
                "subject_name": topic.subject_name,
                "scheduled_date": scheduled_date.isoformat(),
                "duration_minutes": topic.duration_minutes,
                "teacher_persona_id": topic.teacher_persona_id,
                "preparation_due_date": (scheduled_date - timedelta(days=2)).isoformat(),
                "cohort": cohort,
                "learning_path": learning_path,
                "sort_order": 0,
            }
        )

    for day, (activity_type, title, duration) in zip(
        revision_dates, REVISION_ACTIVITIES, strict=False
    ):
        entries.append(
            {
                "activity_type": activity_type,
                "title": title,
                "topic_id": None,
                "subject_id": None,
                "subject_name": None,
                "scheduled_date": day.isoformat(),
                "duration_minutes": duration,
                "teacher_persona_id": None,
                "preparation_due_date": (day - timedelta(days=2)).isoformat(),
                "cohort": cohort,
                "learning_path": learning_path,
                "sort_order": 0,
            }
        )

    return SchedulingResult(
        entries=entries,
        conflicts=conflicts,
        available_teaching_days=len(teaching_dates),
        required_topic_count=len(topics),
        scheduled_topic_count=len(scheduled_topics),
        unscheduled_topic_ids=[
            topic.id for topic in topics if topic.id not in {item.id for item in scheduled_topics}
        ],
        revision_dates=[day.isoformat() for day in revision_dates],
    )


__all__ = ["SchedulingResult", "TopicCandidate", "plan_schedule"]
