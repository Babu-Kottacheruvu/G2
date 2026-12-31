"""Focused tests for grounded doubt responses and current-affairs publication."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from app.common.errors import ConflictError, NotFoundError, ValidationError
from app.extensions.database import db
from app.modules.current_affairs.schemas import CurrentAffairInput
from app.modules.current_affairs.service import CurrentAffairsService
from app.modules.doubt_assistant.models import KnowledgeChunk
from app.modules.doubt_assistant.schemas import DoubtAskRequest
from app.modules.doubt_assistant.service import DoubtAssistantService
from app.modules.lessons.models import ApprovedLessonReference


class FixedEmbeddings:
    def encode(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        return [[1.0] + [0.0] * 383 for _ in texts]


def affair_payload() -> CurrentAffairInput:
    return CurrentAffairInput.model_validate(
        {
            "title": "New Andhra Pradesh policy",
            "title_te": "కొత్త ఆంధ్రప్రదేశ్ విధానం",
            "published_on": "2026-12-30",
            "category": "andhra_pradesh",
            "summary": "A verified policy announcement and its main provisions.",
            "summary_te": "విధాన ప్రకటన మరియు దాని ముఖ్య నిబంధనలు.",
            "content": (
                "The original report describes the policy, its provisions, "
                "and intended beneficiaries."
            ),
            "content_te": "మూల నివేదిక విధానం, దాని నిబంధనలు మరియు లబ్ధిదారులను వివరిస్తుంది.",
            "appsc_relevance": "Useful for Andhra Pradesh governance and public policy questions.",
            "source_published_on": "2026-12-30",
            "sources": [
                {
                    "publication_name": "Official source",
                    "original_url": "https://example.gov.in/policy",
                    "source_published_on": "2026-12-30",
                }
            ],
            "questions": [
                {
                    "question": "Which source supports this practice question?",
                    "question_te": "ఈ అభ్యాస ప్రశ్నకు ఏ మూలం ఆధారం?",
                    "options": {
                        "A": "The supplied report",
                        "B": "An unrelated report",
                        "C": "A guessed source",
                        "D": "No source",
                    },
                    "correct_option_id": "A",
                    "explanation_en": "The report is the attached source.",
                    "explanation_te": "జతచేసిన నివేదికే మూలం.",
                }
            ],
        }
    )


def test_current_affairs_requires_verified_source_and_preserves_versions(app) -> None:
    with app.app_context():
        service = CurrentAffairsService(app.config["SETTINGS"])
        actor_id = "00000000-0000-4000-8000-000000000001"
        article = service.create(affair_payload(), actor_id)
        assert article["workflow_state"] == "DRAFT"
        with pytest.raises(ConflictError):
            service.transition(article["id"], "VERIFIED", actor_id)

        service.transition(article["id"], "UNDER_REVIEW", actor_id, "Ready for review")
        service.transition(article["id"], "VERIFIED", actor_id, "Source checked")
        published = service.transition(article["id"], "PUBLISHED", actor_id)
        assert published["workflow_state"] == "PUBLISHED"

        public_article = service.get_public(article["id"], "student-1")
        assert "correct_option_id" not in public_article["questions"][0]
        with pytest.raises(ValidationError, match="Answer every question"):
            service.submit_quiz(article["id"], {})
        result = service.submit_quiz(article["id"], {public_article["questions"][0]["id"]: "A"})
        assert result["score"] == 1
        assert len(service.history(article["id"])) == 4
        with pytest.raises(ConflictError):
            service.update(article["id"], affair_payload(), actor_id)


def test_doubt_assistant_falls_back_without_retrieved_material_and_isolates_history(app) -> None:
    with app.app_context():
        service = DoubtAssistantService(
            app.config["SETTINGS"],
            embeddings=FixedEmbeddings(),
        )
        answer = service.ask(
            "student-one",
            DoubtAskRequest(question="Explain an unindexed syllabus topic", language="en"),
        )
        assert answer["grounded"] is False
        assert answer["sources"] == []
        history = service.get_history("student-one", answer["conversation_id"])
        assert len(history["messages"]) == 2
        with pytest.raises(NotFoundError):
            service.get_history("student-two", answer["conversation_id"])


def test_rag_index_ingests_only_approved_references_and_returns_real_citation(app) -> None:
    with app.app_context():
        db.session.add_all(
            [
                ApprovedLessonReference(
                    id="00000000-0000-4000-8000-000000000101",
                    title="Verified source document",
                    source_type="government_doc",
                    url="https://example.gov.in/source",
                    content="Only approved source material belongs in the student index.",
                    pages={"12": "Page twelve contains an approved verified fact."},
                    language_code="en",
                    is_approved=True,
                    created_by="00000000-0000-4000-8000-000000000001",
                ),
                ApprovedLessonReference(
                    id="00000000-0000-4000-8000-000000000102",
                    title="Unapproved source document",
                    source_type="government_doc",
                    content="This unapproved text must not be indexed.",
                    pages={},
                    language_code="en",
                    is_approved=False,
                    created_by="00000000-0000-4000-8000-000000000001",
                ),
            ]
        )
        db.session.commit()
        service = DoubtAssistantService(
            app.config["SETTINGS"],
            embeddings=FixedEmbeddings(),
        )
        result = service.index_approved_content()
        assert result["indexed_documents"] == 1
        chunks = db.session.query(KnowledgeChunk).all()
        assert len(chunks) == 1
        retrieved = service._retrieve([1.0] + [0.0] * 383, None, None)
        assert retrieved[0]["citation"]["url"] == "https://example.gov.in/source"
        assert retrieved[0]["citation"]["page_numbers"] == [12]


def test_admin_current_affairs_endpoint_rejects_student_role(client, auth_headers) -> None:
    response = client.get("/api/v1/admin/current-affairs", headers=auth_headers)
    assert response.status_code == 403
