"""Tests for deterministic syllabus scheduling and student coverage."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.common.errors import ConflictError, ValidationError
from app.extensions.database import db
from app.modules.official_syllabus.models import (
    OfficialNotification,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
)
from app.modules.scheduling.algorithm import TopicCandidate, plan_schedule
from app.modules.scheduling.schemas import ScheduleConfig
from app.modules.scheduling.service import SchedulingService
from app.modules.teachers.guidance import TEACHING_REQUIREMENTS, build_teacher_instructions
from app.modules.teachers.models import AITeacherPersona


def _topic(
    topic_id: str,
    *,
    subject_id: str = "subject",
    dependencies: tuple[str, ...] = (),
) -> TopicCandidate:
    return TopicCandidate(
        id=topic_id,
        subject_id=subject_id,
        subject_name=subject_id,
        title=topic_id,
        duration_minutes=60,
        dependencies=dependencies,
    )


def test_plan_respects_dependencies_and_reserves_last_five_exam_days() -> None:
    start = date(2030, 1, 1)
    exam = date(2030, 1, 15)
    result = plan_schedule(
        [_topic("later", dependencies=("prerequisite",)), _topic("prerequisite")],
        learning_start_date=start,
        exam_date=exam,
    )

    topic_entries = [item for item in result.entries if item["activity_type"] == "topic"]
    assert result.feasible
    assert len(topic_entries) == 2
    assert topic_entries[0]["topic_id"] == "prerequisite"
    assert len({item["scheduled_date"] for item in result.entries}) == len(result.entries)
    assert all(
        date.fromisoformat(item["scheduled_date"]) <= exam - timedelta(days=6)
        for item in topic_entries
    )
    assert result.revision_dates == [
        (exam - timedelta(days=offset)).isoformat() for offset in range(5, 0, -1)
    ]


def test_teaching_cutoff_is_day_before_reserved_five_day_revision_window() -> None:
    exam = date(2030, 1, 15)
    last_teaching_day = exam - timedelta(days=6)
    result = plan_schedule(
        [_topic("last-topic")],
        learning_start_date=last_teaching_day,
        exam_date=exam,
    )
    topic_dates = [
        date.fromisoformat(item["scheduled_date"])
        for item in result.entries
        if item["activity_type"] == "topic"
    ]

    assert result.feasible
    assert topic_dates == [last_teaching_day]
    assert result.revision_dates[0] == (exam - timedelta(days=5)).isoformat()

    late_start = plan_schedule(
        [_topic("unscheduled-topic")],
        learning_start_date=exam - timedelta(days=5),
        exam_date=exam,
    )
    assert not late_start.feasible
    assert late_start.unscheduled_topic_ids == ["unscheduled-topic"]
    assert any(conflict["code"] == "insufficient_time" for conflict in late_start.conflicts)


def test_plan_reports_insufficient_days_and_revision_conflicts_without_dropping_topics() -> None:
    start = date(2030, 1, 1)
    exam = date(2030, 1, 10)
    unavailable = {start, start + timedelta(days=1), exam - timedelta(days=3)}
    result = plan_schedule(
        [_topic("a"), _topic("b"), _topic("c")],
        learning_start_date=start,
        exam_date=exam,
        unavailable_dates=unavailable,
    )

    assert not result.feasible
    assert result.scheduled_topic_count == 2
    assert result.unscheduled_topic_ids == ["c"]
    assert {item["code"] for item in result.conflicts} == {
        "insufficient_time",
        "revision_window_conflict",
    }


def test_plan_reports_dependency_cycles() -> None:
    result = plan_schedule(
        [_topic("a", dependencies=("b",)), _topic("b", dependencies=("a",))],
        learning_start_date=date(2030, 1, 1),
        exam_date=date(2030, 1, 20),
    )

    assert not result.feasible
    assert any(conflict["code"] == "dependency_cycle" for conflict in result.conflicts)
    assert set(result.unscheduled_topic_ids) == {"a", "b"}


def test_teacher_guidance_preserves_official_clauses_and_required_behavior() -> None:
    guidance = build_teacher_instructions(
        {
            "teaching_specialization": "History",
            "teaching_methodology": "Examples and bilingual explanations",
            "communication_style": "Encouraging",
            "teaching_depth": "comprehensive",
            "exam_preparation_expertise": "APPSC exam preparation",
        },
        {"title": "Topic title", "official_wording": "Official topic clause."},
        [
            {"title": "First", "official_wording": "First subtopic clause."},
            {"title": "Second", "official_wording": "Second clause."},
        ],
    )

    assert "Official topic clause." in guidance
    assert guidance.index("First subtopic clause.") < guidance.index("Second clause.")
    assert all(requirement in guidance for requirement in TEACHING_REQUIREMENTS)


def test_scheduling_routes_enforce_admin_and_student_auth(client, auth_headers) -> None:
    admin_response = client.post(
        "/api/v1/admin/scheduling/preview",
        json={},
        headers=auth_headers,
    )
    student_response = client.get("/api/v1/scheduling/me/calendar")

    assert admin_response.status_code == 403
    assert student_response.status_code == 401


def test_student_coverage_counts_completed_topics_outside_requested_date_range(app) -> None:
    notification_id = "00000000-0000-0000-0000-000000000001"
    version_id = "00000000-0000-0000-0000-000000000002"
    stage_id = "00000000-0000-0000-0000-000000000003"
    paper_id = "00000000-0000-0000-0000-000000000004"
    subject_id = "00000000-0000-0000-0000-000000000005"
    unit_id = "00000000-0000-0000-0000-000000000006"
    topic_ids = [
        "00000000-0000-0000-0000-000000000007",
        "00000000-0000-0000-0000-000000000008",
    ]
    db.session.add(
        OfficialNotification(
            id=notification_id,
            title="Official notice",
            original_filename="notice.pdf",
            storage_bucket="private",
            storage_path="notice.pdf",
            file_size_bytes=100,
            file_sha256="a" * 64,
            uploaded_by="admin",
        )
    )
    db.session.flush()
    db.session.add(
        OfficialSyllabusVersion(
            id=version_id,
            version_code="test-scheduling-v1",
            notification_id=notification_id,
            title="Test syllabus",
            status="approved",
            is_current=True,
            approved_by="admin",
        )
    )
    db.session.flush()
    nodes = [
        ("stage", stage_id, None, "Stage"),
        ("paper", paper_id, stage_id, "Paper"),
        ("subject", subject_id, paper_id, "Subject"),
        ("unit", unit_id, subject_id, "Unit"),
        ("topic", topic_ids[0], unit_id, "Topic one"),
        ("topic", topic_ids[1], unit_id, "Topic two"),
    ]
    db.session.add_all(
        [
            PublishedSyllabusNode(
                id=node_id,
                version_id=version_id,
                node_type=node_type,
                parent_id=parent_id,
                code=f"{node_type}-{index}",
                title=title,
                official_wording=title,
            )
            for index, (node_type, node_id, parent_id, title) in enumerate(nodes)
        ]
    )
    db.session.add(
        AITeacherPersona(
            id="00000000-0000-0000-0000-000000000009",
            subject_id=subject_id,
            name="Fictional History Guide",
            teaching_specialization="APPSC history syllabus",
            teaching_methodology="Teach official clauses in sequence with examples.",
            communication_style="Clear, encouraging, and exam-focused",
            language_capabilities=["en", "te"],
            teaching_depth="comprehensive",
            recommended_lesson_minutes=60,
            exam_preparation_expertise="APPSC Group 2 topic quizzes and revision",
            created_by="admin",
        )
    )
    db.session.commit()

    start = date.today() + timedelta(days=2)
    exam = start + timedelta(days=14)
    plan = SchedulingService().preview(
        ScheduleConfig(
            syllabus_version_id=version_id,
            learning_start_date=start,
            exam_date=exam,
        ),
        "admin",
    )
    published = SchedulingService().publish(plan["id"], "admin")
    topic_entries = [item for item in published["entries"] if item["activity_type"] == "topic"]
    with pytest.raises(ValidationError, match="through its classroom"):
        SchedulingService().set_completion("student", topic_entries[0]["id"], True)

    calendar = SchedulingService().student_calendar(
        "student",
        start_date=date.fromisoformat(topic_entries[1]["scheduled_date"]),
        end_date=date.fromisoformat(topic_entries[1]["scheduled_date"]),
    )
    assert len(calendar["entries"]) == 1
    assert calendar["completed_topics"] == 0
    assert calendar["pending_topics"] == 2
    assert calendar["syllabus_coverage_percent"] == 0

    replacement_start = date.today() + timedelta(days=30)
    replacement = SchedulingService().preview(
        ScheduleConfig(
            syllabus_version_id=version_id,
            learning_start_date=replacement_start,
            exam_date=replacement_start + timedelta(days=2),
            replaces_schedule_id=published["id"],
        ),
        "admin",
    )
    with pytest.raises(ConflictError):
        SchedulingService().publish(replacement["id"], "admin")
    assert SchedulingService().get_plan(published["id"])["is_current"]
