from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.common.errors import ConflictError, NotFoundError
from app.extensions.database import db
from app.modules.lessons.models import ApprovedLessonReference
from app.modules.official_syllabus.models import (
    OfficialNotification,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    new_uuid,
)
from app.modules.quizzes.engine import grade_responses, question_count_for_topics
from app.modules.quizzes.models import AssessmentAttempt
from app.modules.quizzes.schemas import (
    AssessmentDefinitionCreate,
    AssessmentReviewRequest,
    AttemptAnswerBatch,
    AttemptAnswerUpdate,
    AttemptStartRequest,
    QuestionDraft,
    QuestionGenerationOutput,
    QuestionGenerationRequest,
    QuestionReviewRequest,
)
from app.modules.quizzes.service import AssessmentService
from app.modules.scheduling.models import (
    ScheduledClass,
    StudentScheduleProgress,
    SyllabusSchedulePlan,
)


def _approve_assessment(service: AssessmentService, assessment_id: str) -> None:
    service.submit_assessment(assessment_id, "admin-user")
    service.review_assessment(
        assessment_id,
        AssessmentReviewRequest(approved=True),
        "admin-user",
    )


def _seed_tree() -> dict[str, str]:
    notification_id = new_uuid()
    version_id = new_uuid()
    stage_id, paper_id, subject_id, unit_id, topic_id, topic_two_id = (new_uuid() for _ in range(6))
    db.session.add(
        OfficialNotification(
            id=notification_id,
            title="APPSC Group-II test notification",
            original_filename="test.pdf",
            storage_bucket="official-notifications",
            storage_path="test/test.pdf",
            file_size_bytes=100,
            file_sha256="b" * 64,
            uploaded_by="admin-user",
            status="approved",
        )
    )
    db.session.add(
        OfficialSyllabusVersion(
            id=version_id,
            version_code=f"QUIZ-{version_id[:8]}",
            notification_id=notification_id,
            title="APPSC Group-II test syllabus",
            status="approved",
            is_current=True,
            approved_by="admin-user",
        )
    )
    nodes = [
        (stage_id, None, "stage", "Screening Test"),
        (paper_id, stage_id, "paper", "Paper I"),
        (subject_id, paper_id, "subject", "Indian Polity"),
        (unit_id, subject_id, "unit", "Constitution"),
        (topic_id, unit_id, "topic", "Fundamental Rights"),
        (topic_two_id, unit_id, "topic", "Directive Principles"),
    ]
    db.session.add_all(
        [
            PublishedSyllabusNode(
                id=node_id,
                version_id=version_id,
                parent_id=parent_id,
                node_type=node_type,
                code=node_type + node_id[:6],
                title=title,
                official_wording=title,
                source_pages=[3],
                source_excerpt=f"Source text for {title}",
            )
            for node_id, parent_id, node_type, title in nodes
        ]
    )
    db.session.commit()
    return {
        "version": version_id,
        "stage": stage_id,
        "paper": paper_id,
        "subject": subject_id,
        "unit": unit_id,
        "topic": topic_id,
        "topic_two": topic_two_id,
    }


def _question(
    tree: dict[str, str], *, topic_id: str | None = None, label: str = "A"
) -> QuestionDraft:
    return QuestionDraft(
        syllabus_version_id=tree["version"],
        stage_node_id=tree["stage"],
        paper_node_id=tree["paper"],
        subject_node_id=tree["subject"],
        unit_node_id=tree["unit"],
        topic_node_id=topic_id or tree["topic"],
        question_type="single_choice",
        difficulty="medium",
        prompt_en=f"Question about {label}?",
        prompt_te=f"{label} గురించి ప్రశ్న?",
        options=[
            {"option_id": "A", "text_en": "Option A", "text_te": "ఎంపిక A"},
            {"option_id": "B", "text_en": "Option B", "text_te": "ఎంపిక B"},
            {"option_id": "C", "text_en": "Option C", "text_te": "ఎంపిక C"},
            {"option_id": "D", "text_en": "Option D", "text_te": "ఎంపిక D"},
        ],
        correct_option_id="A",
        explanation_en="The official source supports option A.",
        explanation_te="అధికారిక మూలం ఎంపిక Aకు మద్దతు ఇస్తుంది.",
        option_explanations_en={key: f"Reason for {key}." for key in "ABCD"},
        option_explanations_te={key: f"{key} ఎంపికకు కారణం." for key in "ABCD"},
        source_title="Approved test source",
        source_pages=[3],
        source_excerpt="A reviewed source excerpt.",
    )


def _assessment(
    tree: dict[str, str],
    *,
    kind: str = "topic",
    question_count: int = 3,
    question_bands: list[dict[str, Any]] | None = None,
) -> AssessmentDefinitionCreate:
    return AssessmentDefinitionCreate(
        syllabus_version_id=tree["version"],
        kind=kind,
        title="Polity practice",
        title_te="రాజకీయ శాస్త్ర అభ్యాసం",
        topic_node_id=tree["topic"] if kind == "topic" else None,
        stage_node_id=tree["stage"] if kind == "screening" else None,
        paper_node_id=tree["paper"] if kind in {"mains_paper_i", "mains_paper_ii"} else None,
        question_count=0 if kind == "cumulative" else question_count,
        question_bands=question_bands
        or [{"minimum_topics": 1, "maximum_topics": None, "question_count": question_count}],
        duration_minutes=30,
        marks_per_question=1,
        negative_marking_numerator=1,
        negative_marking_denominator=3,
        difficulty_distribution={"easy": 0, "medium": 100, "hard": 0},
        question_types=["single_choice"],
    )


def test_grading_uses_configured_fractional_penalty_and_zero_for_unanswered() -> None:
    question_snapshot = {
        "stable_question_id": "question-a",
        "question_version_id": "version-a",
        "question_type": "single_choice",
        "difficulty": "medium",
        "topic": {"id": "topic-a", "title": "Topic A"},
        "prompt_en": "Question?",
        "prompt_te": "ప్రశ్న?",
        "options": [{"option_id": key, "text_en": key, "text_te": key} for key in "ABCD"],
        "answer_key": {"correct_option_id": "A"},
        "explanations": {"en": "English", "te": "తెలుగు"},
        "option_explanations": {
            "en": {key: key for key in "ABCD"},
            "te": {key: key for key in "ABCD"},
        },
        "source": {"title": "Approved source"},
    }
    result = grade_responses(
        [
            {"question_snapshot": question_snapshot, "selected_option_id": "A"},
            {
                "question_snapshot": {**question_snapshot, "stable_question_id": "question-b"},
                "selected_option_id": "B",
            },
            {
                "question_snapshot": {**question_snapshot, "stable_question_id": "question-c"},
                "selected_option_id": None,
            },
        ],
        {
            "marks_per_question": "1",
            "negative_marking_numerator": 1,
            "negative_marking_denominator": 3,
        },
    )

    assert result["score"] == pytest.approx(2 / 3)
    assert result["maximum_score"] == 3
    assert result["correct_count"] == 1
    assert result["incorrect_count"] == 1
    assert result["unanswered_count"] == 1
    assert result["negative_marks"] == pytest.approx(1 / 3)
    assert result["accuracy"] == 50


def test_attempt_hides_answers_then_grades_and_preserves_question_version(app) -> None:
    with app.app_context():
        tree = _seed_tree()
        service = AssessmentService(app.config["SETTINGS"])
        for index in range(3):
            question = service.create_question(_question(tree, label=str(index)), "admin-user")
            service.review_question(
                question["id"],
                QuestionReviewRequest(verified=True),
                "admin-user",
            )
        assessment = service.create_assessment(_assessment(tree), "admin-user")
        _approve_assessment(service, assessment["id"])
        service.publish_assessment(assessment["id"], "admin-user")

        started = service.start_attempt(
            "student-one",
            assessment["id"],
            AttemptStartRequest(idempotency_key="start-request-001"),
        )
        assert started["status"] == "in_progress"
        assert len(started["questions"]) == 3
        assert all("correct_option_id" not in question for question in started["questions"])
        assert "result" not in started
        with pytest.raises(NotFoundError):
            service.get_attempt("student-two", started["id"])

        service.save_answers(
            "student-one",
            started["id"],
            AttemptAnswerBatch(
                answers=[
                    AttemptAnswerUpdate(
                        question_id=started["questions"][0]["id"],
                        selected_option_id="A",
                        is_marked_for_review=False,
                    ),
                    AttemptAnswerUpdate(
                        question_id=started["questions"][1]["id"],
                        selected_option_id="B",
                        is_marked_for_review=True,
                    ),
                ]
            ),
        )
        result_response = service.submit_attempt("student-one", started["id"], "submit-request-001")
        result = result_response["result"]
        assert result_response["status"] == "submitted"
        assert result["correct_count"] == 1
        assert result["incorrect_count"] == 1
        assert result["unanswered_count"] == 1
        assert result["maximum_score"] == 3
        assert result["negative_marks"] == pytest.approx(1 / 3)
        assert result["score"] == pytest.approx(2 / 3)
        assert result["review"][1]["selected_option"]["text_en"] == "Option B"
        assert result["review"][1]["correct_option"]["option_id"] == "A"
        assert set(result["review"][1]["option_explanations_te"]) == set("ABCD")
        duplicate = service.submit_attempt("student-one", started["id"], "submit-request-001")
        assert duplicate["result"] == result

        original_version = result["review"][0]["question_version_id"]
        stable_id = result["review"][0]["question_id"]
        changed = _question(tree, label="revised")
        changed.prompt_en = "Updated content belongs to a later version."
        service.update_question(stable_id, changed, "admin-user")
        persisted_attempt = db.session.get(AssessmentAttempt, started["id"])
        assert persisted_attempt is not None
        assert (
            persisted_attempt.result_snapshot["review"][0]["question_version_id"]
            == original_version
        )
        assert persisted_attempt.result_snapshot["review"][0]["prompt_en"] != changed.prompt_en


def test_cumulative_assessment_uses_completed_topics_and_configured_bands(app) -> None:
    with app.app_context():
        tree = _seed_tree()
        service = AssessmentService(app.config["SETTINGS"])
        for label in ("one", "two"):
            question = service.create_question(_question(tree, label=label), "admin-user")
            service.review_question(
                question["id"],
                QuestionReviewRequest(verified=True),
                "admin-user",
            )
        assessment = service.create_assessment(
            _assessment(
                tree,
                kind="cumulative",
                question_count=2,
                question_bands=[{"minimum_topics": 1, "maximum_topics": 1, "question_count": 2}],
            ),
            "admin-user",
        )
        _approve_assessment(service, assessment["id"])
        service.publish_assessment(assessment["id"], "admin-user")
        with pytest.raises(ConflictError, match="Complete at least one"):
            service.start_attempt(
                "student-one",
                assessment["id"],
                AttemptStartRequest(idempotency_key="cumulative-request-1"),
            )

        plan_id = new_uuid()
        entry_id = new_uuid()
        plan = SyllabusSchedulePlan(
            id=plan_id,
            syllabus_version_id=tree["version"],
            exam_date=date.today() + timedelta(days=30),
            learning_start_date=date.today(),
            learning_path="group2",
            cohort="default",
            status="published",
            is_current=True,
            created_by="admin-user",
        )
        entry = ScheduledClass(
            id=entry_id,
            cohort="default",
            learning_path="group2",
            scheduled_date=date.today(),
            status="scheduled",
            schedule_plan_id=plan_id,
            syllabus_topic_id=tree["topic"],
            subject_id=tree["subject"],
            activity_type="topic",
            title="Fundamental Rights",
            duration_minutes=45,
        )
        progress = StudentScheduleProgress(
            profile_id="student-one",
            schedule_entry_id=entry_id,
            status="completed",
            completion_confirmed=True,
            completed_at=datetime.now(UTC),
        )
        db.session.add_all([plan, entry, progress])
        db.session.commit()

        attempt = service.start_attempt(
            "student-one",
            assessment["id"],
            AttemptStartRequest(idempotency_key="cumulative-request-2"),
        )
        assert len(attempt["questions"]) == 2
        assert (
            question_count_for_topics(
                31,
                [
                    {"minimum_topics": 1, "maximum_topics": 5, "question_count": 10},
                    {"minimum_topics": 6, "maximum_topics": 10, "question_count": 20},
                    {"minimum_topics": 11, "maximum_topics": 20, "question_count": 30},
                    {"minimum_topics": 21, "maximum_topics": 30, "question_count": 50},
                    {"minimum_topics": 31, "maximum_topics": None, "question_count": 75},
                ],
            )
            == 75
        )


def test_question_generation_is_always_pending_human_review(app) -> None:
    class FakeGenerator:
        def generate(self, request, *, topic, references):
            return QuestionGenerationOutput(
                prompt_en="Which item is supported by the source?",
                prompt_te="మూలం మద్దతు ఇచ్చే అంశం ఏది?",
                options=[{"option_id": key, "text_en": key, "text_te": key} for key in "ABCD"],
                correct_option_id="A",
                explanation_en="Source evidence supports A.",
                explanation_te="మూల ఆధారం Aకు మద్దతు ఇస్తుంది.",
                option_explanations_en={key: f"Reason {key}" for key in "ABCD"},
                option_explanations_te={key: f"కారణం {key}" for key in "ABCD"},
            )

    with app.app_context():
        tree = _seed_tree()
        reference = ApprovedLessonReference(
            title="Approved source",
            source_type="government_doc",
            content="Reviewed factual excerpt.",
            pages={3: "Reviewed factual excerpt."},
            is_approved=True,
            created_by="admin-user",
            approved_by="admin-user",
            approved_at=datetime.now(UTC),
        )
        db.session.add(reference)
        db.session.commit()
        service = AssessmentService(app.config["SETTINGS"], FakeGenerator())
        payload = QuestionGenerationRequest(
            syllabus_version_id=tree["version"],
            stage_node_id=tree["stage"],
            paper_node_id=tree["paper"],
            subject_node_id=tree["subject"],
            unit_node_id=tree["unit"],
            topic_node_id=tree["topic"],
            question_type="assertion_reason",
            difficulty="hard",
            approved_reference_ids=[str(reference.id)],
        )
        generated = service.generate_question(payload, "admin-user")
        assert generated["verification_status"] == "pending_review"
        assert generated["is_ai_generated"] is True
        assert generated["source"]["reference_ids"] == [str(reference.id)]

        reviewed = service.review_question(
            generated["id"],
            QuestionReviewRequest(verified=True, reviewer_note="Source checked."),
            "admin-user",
        )
        assert reviewed["verification_status"] == "verified"


def test_attempt_start_idempotency_is_scoped_and_expiration_is_server_graded(app) -> None:
    with app.app_context():
        tree = _seed_tree()
        service = AssessmentService(app.config["SETTINGS"])
        question = service.create_question(_question(tree), "admin-user")
        service.review_question(
            question["id"],
            QuestionReviewRequest(verified=True),
            "admin-user",
        )
        assessment = service.create_assessment(
            _assessment(tree, question_count=1),
            "admin-user",
        )
        _approve_assessment(service, assessment["id"])
        service.publish_assessment(assessment["id"], "admin-user")

        payload = AttemptStartRequest(idempotency_key="same-start-key")
        attempt = service.start_attempt("student-one", assessment["id"], payload)
        replay = service.start_attempt("student-one", assessment["id"], payload)
        assert replay["id"] == attempt["id"]

        other = _assessment(tree, question_count=1).model_copy(update={"title": "Another quiz"})
        other_assessment = service.create_assessment(other, "admin-user")
        _approve_assessment(service, other_assessment["id"])
        service.publish_assessment(other_assessment["id"], "admin-user")
        with pytest.raises(ConflictError, match="different assessment"):
            service.start_attempt("student-one", other_assessment["id"], payload)

        persisted = db.session.get(AssessmentAttempt, attempt["id"])
        assert persisted is not None
        persisted.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.session.commit()

        expired = service.get_attempt("student-one", attempt["id"])
        assert expired["status"] == "expired"
        assert expired["result"]["unanswered_count"] == 1
        assert expired["result"]["review"][0]["correct_option"]["option_id"] == "A"
        assert service.get_attempt("student-one", attempt["id"])["result"] == expired["result"]
