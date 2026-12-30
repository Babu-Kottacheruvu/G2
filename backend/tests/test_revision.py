from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.config.settings import Settings
from app.extensions.database import db
from app.modules.official_syllabus.models import (
    OfficialNotification,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    new_uuid,
)
from app.modules.quizzes.models import AssessmentAttempt, AssessmentDefinition
from app.modules.revision.models import StudentRevisionTask
from app.modules.revision.service import StudentLearningService
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
)

PROFILE_ID = "test-user-001"


def _seed_learning_plan(*, create_attempts: int = 0) -> dict[str, str]:
    notification_id, version_id = new_uuid(), new_uuid()
    stage_id, paper_id, subject_id, unit_id, topic_id = (new_uuid() for _ in range(5))
    db.session.add(
        OfficialNotification(
            id=notification_id,
            title="Test syllabus",
            original_filename="test.pdf",
            storage_bucket="private-test",
            storage_path="test/test.pdf",
            file_size_bytes=100,
            file_sha256="a" * 64,
            uploaded_by="admin-user",
            status="approved",
        )
    )
    db.session.add(
        OfficialSyllabusVersion(
            id=version_id,
            version_code=f"REV-{version_id[:8]}",
            notification_id=notification_id,
            title="Test syllabus",
            status="approved",
            is_current=True,
            approved_by="admin-user",
            exam_year=date.today().year + 1,
        )
    )
    nodes = [
        (stage_id, None, "stage", "Screening"),
        (paper_id, stage_id, "paper", "Paper I"),
        (subject_id, paper_id, "subject", "Civics"),
        (unit_id, subject_id, "unit", "Institutions"),
        (topic_id, unit_id, "topic", "Topic One"),
    ]
    db.session.add_all(
        [
            PublishedSyllabusNode(
                id=node_id,
                version_id=version_id,
                parent_id=parent_id,
                node_type=node_type,
                code=f"{node_type}-{node_id[:6]}",
                title=title,
                official_wording=title,
                source_pages=[1],
                source_excerpt=title,
                node_metadata={"is_high_yield": True} if node_type == "topic" else None,
            )
            for node_id, parent_id, node_type, title in nodes
        ]
    )
    plan = SyllabusSchedulePlan(
        id=new_uuid(),
        syllabus_version_id=version_id,
        exam_date=date.today() + timedelta(days=45),
        learning_start_date=date.today() - timedelta(days=4),
        learning_path="group2",
        cohort="default",
        created_by="admin-user",
        status="published",
        is_current=True,
    )
    db.session.add(plan)
    entry = ScheduledClass(
        id=new_uuid(),
        cohort="default",
        learning_path="group2",
        scheduled_date=date.today() - timedelta(days=1),
        session_number=1,
        status="scheduled",
        schedule_plan_id=plan.id,
        syllabus_topic_id=topic_id,
        subject_id=subject_id,
        activity_type="topic",
        title="Topic One",
        duration_minutes=45,
    )
    db.session.add(entry)
    db.session.flush()
    db.session.add(
        StudentScheduleProgress(
            profile_id=PROFILE_ID,
            schedule_entry_id=entry.id,
            status="completed",
            completed_at=datetime.now(UTC) - timedelta(days=1),
            completion_confirmed=True,
        )
    )
    for index in range(create_attempts):
        assessment_id = new_uuid()
        db.session.add(
            AssessmentDefinition(
                id=assessment_id,
                syllabus_version_id=version_id,
                kind="topic",
                title=f"Topic quiz {index + 1}",
                title_te=f"ప్రశ్నావళి {index + 1}",
                topic_node_id=topic_id,
                question_count=3,
                question_bands=[],
                duration_minutes=20,
                marks_per_question=1,
                negative_marking_numerator=0,
                negative_marking_denominator=1,
                difficulty_distribution={"easy": 100, "medium": 0, "hard": 0},
                question_types=["single_choice"],
                created_by="admin-user",
                status="published",
                published_at=datetime.now(UTC),
            )
        )
        db.session.flush()
        submitted_at = datetime.now(UTC) - timedelta(days=2 - index)
        review = []
        for question_index in range(3):
            is_correct = index == 0 and question_index == 0
            review.append(
                {
                    "question_id": f"stable-question-{question_index}",
                    "selected_option_id": "A",
                    "is_correct": is_correct,
                    "topic": {
                        "id": topic_id,
                        "title": "Topic One",
                        "unit_id": unit_id,
                        "unit_title": "Institutions",
                        "subject_id": subject_id,
                        "subject_title": "Civics",
                    },
                }
            )
        db.session.add(
            AssessmentAttempt(
                id=new_uuid(),
                assessment_id=assessment_id,
                profile_id=PROFILE_ID,
                idempotency_key=f"start-{index}",
                attempt_number=1,
                syllabus_version_id=version_id,
                definition_snapshot={"title": f"Topic quiz {index + 1}", "kind": "topic"},
                started_at=submitted_at - timedelta(minutes=10),
                expires_at=submitted_at + timedelta(minutes=20),
                submitted_at=submitted_at,
                time_spent_seconds=600,
                status="submitted",
                score=Decimal("1"),
                maximum_score=Decimal("3"),
                correct_count=1 if index == 0 else 0,
                incorrect_count=2 if index == 0 else 3,
                unanswered_count=0,
                negative_marks=Decimal("0"),
                result_snapshot={"accuracy": 33.33, "review": review},
            )
        )
    db.session.commit()
    return {
        "version": version_id,
        "topic": topic_id,
        "subject": subject_id,
        "entry": str(entry.id),
    }


def _service() -> StudentLearningService:
    return StudentLearningService(
        Settings(
            flask_env="testing",
            database_url="sqlite:///:memory:",
            analytics_weak_min_questions=5,
            analytics_weak_min_assessments=2,
            analytics_weak_min_confidence=0.7,
            analytics_weak_accuracy_threshold=60,
        )
    )


def test_student_dashboard_uses_saved_progress_and_attempt_records(app: Any) -> None:
    with app.app_context():
        _seed_learning_plan(create_attempts=2)
        dashboard = _service().dashboard(PROFILE_ID, "Test Student")

        assert dashboard["student_name"] == "Test Student"
        assert dashboard["metrics"]["completed_topics"] == 1
        assert dashboard["metrics"]["pending_topics"] == 0
        assert dashboard["metrics"]["syllabus_coverage_percent"] == 100
        assert dashboard["metrics"]["correct_answers"] == 1
        assert dashboard["metrics"]["incorrect_answers"] == 5
        assert dashboard["metrics"]["study_time_seconds"] == 1200
        assert dashboard["subjects"][0]["completed_topics"] == 1
        assert dashboard["weak_areas"][0]["weak_status"] == "weak"
        assert len(dashboard["revision_tasks"]) == 1
        assert dashboard["revision_tasks"][0]["interval_days"] == 1


def test_weak_area_requires_multiple_assessments_and_confidence(app: Any) -> None:
    with app.app_context():
        tree = _seed_learning_plan(create_attempts=1)
        analytics = _service().analytics(PROFILE_ID)

        topic = next(
            row
            for row in analytics["topic_performance"]
            if row["topic_id"] == tree["topic"]
        )
        assert topic["accuracy"] == 33.33
        assert topic["assessment_count"] == 1
        assert topic["weak_status"] == "insufficient_data"
        assert analytics["weak_areas"] == []


def test_revision_tasks_are_deduplicated_and_advance_interval_after_review(app: Any) -> None:
    with app.app_context():
        tree = _seed_learning_plan()
        service = _service()

        assert service.sync_revision_tasks(PROFILE_ID)["created"] == 1
        assert service.sync_revision_tasks(PROFILE_ID)["created"] == 0
        task = db.session.scalar(
            db.select(StudentRevisionTask).where(
                StudentRevisionTask.profile_id == PROFILE_ID,
                StudentRevisionTask.topic_node_id == tree["topic"],
                StudentRevisionTask.status == "pending",
            )
        )
        assert task is not None
        service.start_revision(PROFILE_ID, str(task.id))
        result = service.complete_revision(
            PROFILE_ID,
            str(task.id),
            assessment_attempt_id=None,
        )

        assert result["review"]["accuracy"] is None
        assert result["review"]["duration_seconds"] >= 0
        assert result["next_task"]["review_number"] == 2
        assert result["next_task"]["interval_days"] == 3
        assert len(service.revision_history(PROFILE_ID)) == 1
        active = db.session.scalars(
            db.select(StudentRevisionTask).where(
                StudentRevisionTask.profile_id == PROFILE_ID,
                StudentRevisionTask.topic_node_id == tree["topic"],
                StudentRevisionTask.status == "pending",
            )
        )
        assert len(list(active)) == 1


def test_student_cannot_read_or_complete_another_students_revision_tasks(app: Any) -> None:
    with app.app_context():
        _seed_learning_plan()
        service = _service()
        service.sync_revision_tasks(PROFILE_ID)
        task = db.session.scalar(
            db.select(StudentRevisionTask).where(
                StudentRevisionTask.profile_id == PROFILE_ID,
                StudentRevisionTask.status == "pending",
            )
        )
        assert task is not None

        from app.common.errors import NotFoundError

        try:
            service.start_revision("different-student", str(task.id))
        except NotFoundError:
            pass
        else:
            raise AssertionError("A different student must not access the revision task")

        assert service.list_revision_tasks("different-student")["tasks"] == []


def test_dashboard_and_analytics_are_empty_without_learning_history(app: Any) -> None:
    with app.app_context():
        dashboard = _service().dashboard(PROFILE_ID, None)
        analytics = _service().analytics(PROFILE_ID)

        assert dashboard["metrics"]["assessment_count"] == 0
        assert dashboard["metrics"]["average_quiz_score_percent"] is None
        assert dashboard["metrics"]["syllabus_coverage_percent"] == 0
        assert dashboard["weak_areas"] == []
        assert analytics["topic_performance"] == []
        assert analytics["weekly_activity"]


def test_student_learning_routes_require_student_authentication(
    client: Any, auth_headers: Any
) -> None:
    unauthenticated = client.get("/api/v1/learning/dashboard")
    authenticated = client.get("/api/v1/learning/dashboard", headers=auth_headers)

    assert unauthenticated.status_code == 401
    assert authenticated.status_code == 200
    assert authenticated.get_json()["data"]["metrics"]["assessment_count"] == 0
