"""Focused tests for bilingual generation, traceability, and human publication gates."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.common.errors import ConflictError
from app.extensions.database import db
from app.modules.lessons.inference import GroqLessonGenerator, InferenceResult
from app.modules.lessons.models import GeneratedLesson, LessonGenerationJob
from app.modules.lessons.quality import validate_lesson_quality
from app.modules.lessons.schemas import (
    ApprovedReferenceCreate,
    BilingualLessonContent,
    LessonGenerationRequest,
    LessonReviewRequest,
    SourceCitation,
)
from app.modules.lessons.service import LessonGenerationService
from app.modules.official_syllabus.models import (
    OfficialNotification,
    OfficialNotificationPage,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    new_uuid,
)
from app.modules.teachers.models import AITeacherPersona


def _build_language(language: str, subtopic_id: str, reference_id: str) -> dict[str, Any]:
    is_english = language == "en"
    text = (
        "Explain the official topic carefully with its evidence, context, relevance, "
        "cause, result, and examination significance. "
        if is_english
        else "ఈ అధికారిక అంశాన్ని ఆధారాలు, నేపథ్యం, ప్రాముఖ్యత, కారణాలు, ఫలితాలు మరియు పరీక్షా దృష్టితో సమగ్రంగా వివరించాలి. "
    ) * 2
    title = "Lesson title" if is_english else "పాఠం శీర్షిక"
    summary = "Comprehensive lesson summary." if is_english else "సమగ్ర పాఠ్య సారాంశం."
    citation = {
        "reference_id": reference_id,
        "page_numbers": [1],
        "note": "Official notification page",
    }
    return {
        "language": language,
        "title": title,
        "summary": summary,
        "sections": [
            {
                "section_key": "detailed_explanation",
                "title": "Detailed explanation" if is_english else "వివరణాత్మక వివరణ",
                "content": text,
                "covered_subtopic_ids": [subtopic_id],
                "citations": [citation],
            }
        ],
        "quiz_questions": [
            {
                "question": (f"Question {number}?" if is_english else f"ప్రశ్న {number}?"),
                "options": [
                    {"option_id": "A", "text": "Choice A" if is_english else "ఎంపిక A"},
                    {"option_id": "B", "text": "Choice B" if is_english else "ఎంపిక B"},
                    {"option_id": "C", "text": "Choice C" if is_english else "ఎంపిక C"},
                    {"option_id": "D", "text": "Choice D" if is_english else "ఎంపిక D"},
                ],
                "correct_option_id": "A",
                "explanation": text,
                "covered_subtopic_ids": [subtopic_id],
                "citations": [citation],
            }
            for number in range(1, 4)
        ],
    }


class FakeLessonGenerator:
    model_name = "fake-model"

    def generate_language(
        self,
        *,
        language: str,
        subtopics: list[dict[str, Any]],
        references: list[dict[str, Any]],
        **kwargs: Any,
    ) -> InferenceResult:
        content = BilingualLessonContent.model_validate(
            {
                "english": _build_language("en", subtopics[0]["id"], references[0]["id"]),
                "telugu": _build_language("te", subtopics[0]["id"], references[0]["id"]),
            }
        )
        language_content = content.english if language == "en" else content.telugu
        return InferenceResult(
            content=language_content,
            model=self.model_name,
            prompt_tokens=100,
            completion_tokens=400,
            attempts=1,
        )


def _seed_official_topic() -> tuple[str, str, str]:
    notification_id = new_uuid()
    version_id = new_uuid()
    stage_id, paper_id, subject_id, unit_id, topic_id, subtopic_id = (new_uuid() for _ in range(6))
    notification = OfficialNotification(
        id=notification_id,
        title="APPSC Group-II official notification",
        original_filename="notification.pdf",
        storage_bucket="official-notifications",
        storage_path="test/notification.pdf",
        file_size_bytes=100,
        file_sha256="a" * 64,
        uploaded_by="admin-user",
        status="approved",
    )
    version = OfficialSyllabusVersion(
        id=version_id,
        version_code="G2-LESSON-TEST",
        notification_id=notification_id,
        title="APPSC Group-II Syllabus",
        status="approved",
        is_current=True,
        approved_by="admin-user",
    )
    nodes = [
        PublishedSyllabusNode(
            id=stage_id,
            version_id=version_id,
            parent_id=None,
            node_type="stage",
            code="stage",
            title="Main examination",
            official_wording="Main examination",
        ),
        PublishedSyllabusNode(
            id=paper_id,
            version_id=version_id,
            parent_id=stage_id,
            node_type="paper",
            code="paper",
            title="Paper I",
            official_wording="Paper I",
        ),
        PublishedSyllabusNode(
            id=subject_id,
            version_id=version_id,
            parent_id=paper_id,
            node_type="subject",
            code="subject",
            title="History",
            official_wording="History",
        ),
        PublishedSyllabusNode(
            id=unit_id,
            version_id=version_id,
            parent_id=subject_id,
            node_type="unit",
            code="unit",
            title="Ancient history",
            official_wording="Ancient history",
        ),
        PublishedSyllabusNode(
            id=topic_id,
            version_id=version_id,
            parent_id=unit_id,
            node_type="topic",
            code="topic",
            title="Mauryan administration",
            official_wording="Mauryan administration",
            source_pages=[1],
            source_excerpt="Mauryan administration",
        ),
        PublishedSyllabusNode(
            id=subtopic_id,
            version_id=version_id,
            parent_id=topic_id,
            node_type="subtopic",
            code="subtopic",
            title="Provincial administration",
            official_wording="Provincial administration",
            source_pages=[1],
            source_excerpt="Provincial administration",
        ),
    ]
    persona = AITeacherPersona(
        id=new_uuid(),
        subject_id=subject_id,
        name="Fictional History Teacher",
        teaching_specialization="Ancient Indian history",
        teaching_methodology="Chronology and source-based explanation",
        communication_style="Clear and encouraging",
        language_capabilities=["en", "te"],
        teaching_depth="comprehensive",
        recommended_lesson_minutes=45,
        exam_preparation_expertise="APPSC Group-II",
        created_by="admin-user",
    )
    page = OfficialNotificationPage(
        id=new_uuid(),
        notification_id=notification_id,
        page_number=1,
        raw_text="Official page text about the approved syllabus topic.",
        normalized_text="Official page text about the approved syllabus topic.",
        extraction_method="text",
        is_readable=True,
        char_count=53,
    )
    db.session.add_all([notification, version, *nodes, persona, page])
    db.session.commit()
    return version_id, topic_id, str(persona.id)


def test_quality_requires_each_language_to_cover_subtopics_with_valid_sources() -> None:
    subtopic_id = new_uuid()
    reference_id = new_uuid()
    content = BilingualLessonContent.model_validate(
        {
            "english": _build_language("en", subtopic_id, reference_id),
            "telugu": _build_language("te", subtopic_id, reference_id),
        }
    )
    result = validate_lesson_quality(
        content,
        required_subtopic_ids=[subtopic_id],
        allowed_references={reference_id: {"pages": [1]}},
    )
    assert result["publishable"] is True
    assert result["missing_subtopic_ids"] == []

    content.telugu.sections[0].covered_subtopic_ids = []
    result = validate_lesson_quality(
        content,
        required_subtopic_ids=[subtopic_id],
        allowed_references={reference_id: {"pages": [1]}},
    )
    assert result["publishable"] is False
    assert any(item["code"] == "missing_subtopic_coverage" for item in result["findings"])


def test_source_pages_fall_back_to_reviewed_syllabus_excerpts(app) -> None:
    with app.app_context():
        version_id, topic_id, persona_id = _seed_official_topic()
        page = db.session.query(OfficialNotificationPage).one()
        page.raw_text = "   "
        db.session.commit()
        service = LessonGenerationService(app.config["SETTINGS"], FakeLessonGenerator())
        payload = LessonGenerationRequest(
            syllabus_version_id=version_id,
            topic_id=topic_id,
            teacher_persona_id=persona_id,
        )

        context = service._prepare_context(payload)
        official_source = context["source_catalog"][0]
        assert official_source["pages"]["1"] == (
            "Mauryan administration\nProvincial administration"
        )
        assert context["allowed_references"][official_source["id"]]["pages"] == [1]


def test_lesson_sources_reject_invalid_or_duplicate_page_identifiers() -> None:
    with pytest.raises(ValueError, match="unique positive page numbers"):
        SourceCitation(reference_id="source", page_numbers=[0], note="Claim")
    with pytest.raises(ValueError, match="positive page numbers"):
        ApprovedReferenceCreate(
            title="Approved source",
            source_type="book",
            content="Source excerpt",
            pages={0: "Invalid page"},
        )
    with pytest.raises(ValueError, match="must be unique"):
        LessonGenerationRequest(
            syllabus_version_id="version",
            topic_id="topic",
            teacher_persona_id="teacher",
            approved_reference_ids=["reference", "reference"],
        )


def test_lesson_generation_requires_approval_before_student_publication(app) -> None:
    with app.app_context():
        version_id, topic_id, persona_id = _seed_official_topic()
        service = LessonGenerationService(app.config["SETTINGS"], FakeLessonGenerator())
        payload = LessonGenerationRequest(
            syllabus_version_id=version_id,
            topic_id=topic_id,
            teacher_persona_id=persona_id,
        )
        job_data, should_submit = service.create_generation(payload, "admin-user")
        assert should_submit is True
        service.run_job(app, job_data["id"])
        job = db.session.get(LessonGenerationJob, job_data["id"])
        assert job is not None
        assert job.status == "completed"
        assert job.prompt_tokens == 200
        assert job.completion_tokens == 800
        lesson = db.session.get(GeneratedLesson, job.generated_lesson_id)
        assert lesson is not None
        assert lesson.status == "pending_review"
        assert lesson.is_current is False
        with pytest.raises(ConflictError):
            service.publish_lesson(str(lesson.id), "admin-user")

        approved = service.approve_lesson(
            str(lesson.id),
            LessonReviewRequest(reviewer_note="Reviewed English and Telugu sections."),
            "admin-user",
        )
        assert approved["status"] == "approved"
        assert approved["is_current"] is False
        published = service.publish_lesson(str(lesson.id), "admin-user")
        assert published["status"] == "published"
        active = service.active_lesson(version_id, topic_id)
        assert active["id"] == str(lesson.id)
        assert "correct_option_id" not in active["content"]["english"]["quiz_questions"][0]
        assert "explanation" not in active["content"]["english"]["quiz_questions"][0]


def test_generation_reuses_only_an_approved_current_lesson(app) -> None:
    with app.app_context():
        version_id, topic_id, persona_id = _seed_official_topic()
        service = LessonGenerationService(app.config["SETTINGS"], FakeLessonGenerator())
        payload = LessonGenerationRequest(
            syllabus_version_id=version_id,
            topic_id=topic_id,
            teacher_persona_id=persona_id,
        )
        first_job, _ = service.create_generation(payload, "admin-user")
        service.run_job(app, first_job["id"])
        generated = db.session.get(LessonGenerationJob, first_job["id"])
        assert generated is not None and generated.generated_lesson_id
        lesson = db.session.get(GeneratedLesson, generated.generated_lesson_id)
        assert lesson is not None
        service.approve_lesson(str(lesson.id), LessonReviewRequest(), "admin-user")
        service.publish_lesson(str(lesson.id), "admin-user")

        cached_job, should_submit = service.create_generation(payload, "admin-user")
        assert should_submit is False
        assert cached_job["cached"] is True
        assert cached_job["generated_lesson_id"] == str(lesson.id)


class _RetryError(Exception):
    status_code = 429


def test_groq_lesson_generator_retries_rate_limits_with_exponential_backoff(app) -> None:
    response = _build_language("en", "subtopic-id", "reference-id")
    response["quiz_questions"] = response["quiz_questions"][:3]

    class FakeCompletions:
        calls = 0

        def create(self, **kwargs: Any) -> Any:
            self.calls += 1
            if self.calls == 1:
                raise _RetryError("rate limited")
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=__import__("json").dumps(response))
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=20, completion_tokens=90),
            )

    completions = FakeCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    delays: list[float] = []
    settings = app.config["SETTINGS"].model_copy(
        update={
            "groq_api_key": "test-key",
            "lesson_generation_retry_base_seconds": 0.25,
        }
    )
    generator = GroqLessonGenerator(settings, client=client, sleep=delays.append)
    result = generator.generate_language(
        language="en",
        syllabus_version={},
        subject={},
        unit={},
        topic={},
        subtopics=[],
        teacher={},
        references=[],
        previous_context=None,
    )
    assert result.attempts == 2
    assert result.prompt_tokens == 20
    assert result.completion_tokens == 90
    assert delays == [0.25]


def test_generation_endpoint_requires_staff_authorization(client, auth_headers) -> None:
    response = client.post(
        "/api/v1/admin/lessons/generations",
        json={},
        headers=auth_headers,
    )
    assert response.status_code == 403
