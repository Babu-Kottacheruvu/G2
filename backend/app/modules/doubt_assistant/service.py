"""Multilingual approved-content ingestion, vector retrieval, and grounded answers."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from typing import Any, Protocol

from groq import Groq
from sqlalchemy import select, text

from app.common.errors import ExternalServiceError, NotFoundError
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.doubt_assistant.models import DoubtConversation, DoubtMessage, KnowledgeChunk
from app.modules.doubt_assistant.schemas import DoubtAskRequest, GroundedAnswer
from app.modules.lessons.models import ApprovedLessonReference, GeneratedLesson
from app.modules.official_syllabus.models import PublishedSyllabusNode, new_uuid


class EmbeddingProvider(Protocol):
    def encode(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]: ...


class GroqCompletionClient(Protocol):
    chat: Any


class FastEmbedProvider:
    """Uses the configured multilingual E5 encoder; model output is 384-dimensional."""

    def __init__(self, model_name: str) -> None:
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise ExternalServiceError(
                "Install the backend fastembed dependency to enable doubt retrieval",
                code="embedding_dependency_missing",
            ) from exc
        self._model = TextEmbedding(model_name=model_name, threads=2)

    def encode(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        method = self._model.query_embed if query else self._model.passage_embed
        return [vector.tolist() for vector in method(list(texts))]


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def _text_chunks(value: str, max_chars: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", value) if part.strip()]
    result: list[str] = []
    for paragraph in paragraphs:
        words = paragraph.split()
        current: list[str] = []
        current_length = 0
        for word in words:
            next_length = current_length + len(word) + int(bool(current))
            if current and next_length > max_chars:
                result.append(" ".join(current))
                current = []
                current_length = 0
            current.append(word)
            current_length += len(word) + int(current_length > 0)
        if current:
            result.append(" ".join(current))
    return result


class DoubtAssistantService:
    def __init__(
        self,
        settings: Settings,
        *,
        embeddings: EmbeddingProvider | None = None,
        client: GroqCompletionClient | None = None,
    ) -> None:
        self.settings = settings
        self._embeddings = embeddings
        self._client = client

    def _encoder(self) -> EmbeddingProvider:
        if self._embeddings is None:
            self._embeddings = FastEmbedProvider(self.settings.rag_embedding_model)
        return self._embeddings

    def _groq(self) -> GroqCompletionClient:
        if self._client is None:
            if not self.settings.groq_api_key:
                raise ExternalServiceError(
                    "GROQ_API_KEY is not configured", code="groq_not_configured"
                )
            self._client = Groq(
                api_key=self.settings.groq_api_key,
                timeout=self.settings.groq_doubt_timeout_seconds,
                max_retries=0,
            )
        return self._client

    def index_approved_content(self) -> dict[str, int | str]:
        chunks: list[dict[str, Any]] = []
        lessons = db.session.scalars(
            select(GeneratedLesson).where(
                GeneratedLesson.status == "published",
                GeneratedLesson.is_current.is_(True),
            )
        )
        for lesson in lessons:
            topic = db.session.get(PublishedSyllabusNode, lesson.topic_id)
            bilingual = lesson.content or {}
            for language_key in ("english", "telugu"):
                language_content = bilingual.get(language_key) or {}
                language = language_content.get(
                    "language", "en" if language_key == "english" else "te"
                )
                for section in language_content.get("sections", []):
                    section_text = str(section.get("content", "")).strip()
                    pages = sorted(
                        {
                            page
                            for citation in section.get("citations", [])
                            for page in citation.get("page_numbers", [])
                        }
                    )
                    for part_number, part in enumerate(
                        _text_chunks(section_text, self.settings.rag_chunk_characters)
                    ):
                        chunks.append(
                            self._chunk(
                                source_type="lesson",
                                source_id=str(lesson.id),
                                lesson_id=str(lesson.id),
                                reference_id=None,
                                subject_id=str(lesson.subject_id),
                                topic_id=str(lesson.topic_id),
                                source_title=str(topic.title if topic else "Approved lesson"),
                                section_key=(
                                    f"{language}:{section.get('section_key', 'section')}:"
                                    f"{part_number}"
                                ),
                                content=part,
                                page_numbers=pages,
                            )
                        )

        references = db.session.scalars(
            select(ApprovedLessonReference).where(ApprovedLessonReference.is_approved.is_(True))
        )
        for reference in references:
            pages = reference.pages or {}
            materials = (
                [(f"page-{number}", content, [int(number)]) for number, content in pages.items()]
                if pages
                else [("document", reference.content, [])]
            )
            for section_key, source_text, page_numbers in materials:
                for part_number, part in enumerate(
                    _text_chunks(str(source_text), self.settings.rag_chunk_characters)
                ):
                    chunks.append(
                        self._chunk(
                            source_type="reference",
                            source_id=str(reference.id),
                            lesson_id=None,
                            reference_id=str(reference.id),
                            subject_id=None,
                            topic_id=None,
                            source_title=reference.title,
                            section_key=f"{section_key}:{part_number}",
                            content=part,
                            page_numbers=page_numbers,
                        )
                    )

        if not chunks:
            return {
                "indexed_documents": 0,
                "indexed_chunks": 0,
                "message": "No approved lesson or reference content found",
            }
        vectors = self._encoder().encode([item["content"] for item in chunks])
        if len(vectors) != len(chunks) or any(
            len(vector) != self.settings.rag_embedding_dimensions for vector in vectors
        ):
            raise ExternalServiceError(
                "Embedding provider returned vectors with an unexpected shape",
                code="invalid_embedding_dimensions",
            )

        db.session.query(KnowledgeChunk).delete()
        for item, vector in zip(chunks, vectors, strict=True):
            db.session.add(
                KnowledgeChunk(
                    id=item["id"],
                    source_type=item["source_type"],
                    source_id=item["source_id"],
                    lesson_id=item["lesson_id"],
                    reference_id=item["reference_id"],
                    subject_id=item["subject_id"],
                    topic_id=item["topic_id"],
                    source_title=item["source_title"],
                    section_key=item["section_key"],
                    content=item["content"],
                    page_numbers=item["page_numbers"],
                    embedding_json=vector,
                    content_hash=item["content_hash"],
                )
            )
            if db.engine.dialect.name == "postgresql":
                db.session.execute(
                    text(
                        "UPDATE public.knowledge_chunks "
                        "SET embedding_vector = CAST(:embedding AS vector) "
                        "WHERE id = CAST(:chunk_id AS uuid)"
                    ),
                    {
                        "embedding": "[" + ",".join(f"{value:.8f}" for value in vector) + "]",
                        "chunk_id": item["id"],
                    },
                )
        db.session.commit()
        return {
            "indexed_documents": len({item["source_id"] for item in chunks}),
            "indexed_chunks": len(chunks),
        }

    def ask(self, profile_id: str, payload: DoubtAskRequest) -> dict[str, Any]:
        conversation = self._conversation(profile_id, payload.conversation_id)
        if conversation.title == "New doubt":
            conversation.title = payload.question[:180]
        query_vector = self._encoder().encode([payload.question], query=True)[0]
        retrieved = self._retrieve(query_vector, payload.subject_id, payload.topic_id)
        confidence = float(retrieved[0]["similarity"]) if retrieved else 0.0

        user_message = DoubtMessage(
            id=new_uuid(),
            conversation_id=conversation.id,
            role="user",
            content=payload.question,
            language=payload.language,
        )
        db.session.add(user_message)

        if not retrieved or confidence < self.settings.rag_min_similarity:
            answer_en = (
                "I could not find enough relevant material in approved lessons or verified sources "
                "to answer this reliably. Try a more specific syllabus question."
            )
            answer_te = (
                "ఆమోదించిన పాఠాలు లేదా ధృవీకరించిన మూలాల్లో ఈ ప్రశ్నకు నమ్మకంగా సమాధానం ఇవ్వడానికి "
                "సరిపడ సమాచారం లభించలేదు. దయచేసి సిలబస్‌కు సంబంధించిన మరింత నిర్దిష్టమైన ప్రశ్న అడగండి."
            )
            answer = GroundedAnswer(answer_en=answer_en, answer_te=answer_te)
            sources: list[dict[str, Any]] = []
        else:
            answer = self._generate_answer(payload, retrieved)
            sources = [item["citation"] for item in retrieved]

        chosen_answer = answer.answer_te if payload.language == "te" else answer.answer_en
        assistant_message = DoubtMessage(
            id=new_uuid(),
            conversation_id=conversation.id,
            role="assistant",
            content=chosen_answer,
            language=payload.language,
            subject_id=answer.subject_id,
            subject_name=answer.subject_name,
            topic_id=answer.topic_id,
            topic_name=answer.topic_name,
            example=answer.example_te if payload.language == "te" else answer.example_en,
            related_topics=answer.related_topics,
            sources=sources,
            confidence=confidence,
        )
        db.session.add(assistant_message)
        conversation.updated_at = db.func.now()
        db.session.commit()
        return {
            "conversation_id": str(conversation.id),
            "message_id": str(assistant_message.id),
            "answer": chosen_answer,
            "answer_en": answer.answer_en,
            "answer_te": answer.answer_te,
            "example": answer.example_te if payload.language == "te" else answer.example_en,
            "example_en": answer.example_en,
            "example_te": answer.example_te,
            "subject": {"id": answer.subject_id, "name": answer.subject_name},
            "topic": {"id": answer.topic_id, "name": answer.topic_name},
            "related_topics": answer.related_topics,
            "sources": sources,
            "confidence": confidence,
            "grounded": bool(sources),
        }

    def list_conversations(self, profile_id: str) -> list[dict[str, Any]]:
        conversations = db.session.scalars(
            select(DoubtConversation)
            .where(
                DoubtConversation.profile_id == str(profile_id),
                DoubtConversation.deleted_at.is_(None),
            )
            .order_by(DoubtConversation.updated_at.desc())
            .limit(100)
        )
        return [
            {
                "id": str(item.id),
                "title": item.title,
                "created_at": item.created_at.isoformat(),
                "updated_at": item.updated_at.isoformat(),
            }
            for item in conversations
        ]

    def get_history(self, profile_id: str, conversation_id: str) -> dict[str, Any]:
        conversation = self._owned_conversation(profile_id, conversation_id)
        messages = db.session.scalars(
            select(DoubtMessage)
            .where(DoubtMessage.conversation_id == conversation.id)
            .order_by(DoubtMessage.created_at, DoubtMessage.id)
        )
        return {
            "conversation": {"id": str(conversation.id), "title": conversation.title},
            "messages": [
                {
                    "id": str(item.id),
                    "role": item.role,
                    "content": item.content,
                    "language": item.language,
                    "subject_id": str(item.subject_id) if item.subject_id else None,
                    "subject_name": item.subject_name,
                    "topic_id": str(item.topic_id) if item.topic_id else None,
                    "topic_name": item.topic_name,
                    "example": item.example,
                    "related_topics": item.related_topics or [],
                    "sources": item.sources or [],
                    "created_at": item.created_at.isoformat(),
                }
                for item in messages
            ],
        }

    def delete_conversation(self, profile_id: str, conversation_id: str) -> None:
        conversation = self._owned_conversation(profile_id, conversation_id)
        from datetime import UTC, datetime

        conversation.deleted_at = datetime.now(UTC)
        db.session.commit()

    def suggestions(self) -> list[dict[str, str]]:
        lessons = db.session.scalars(
            select(GeneratedLesson)
            .where(
                GeneratedLesson.status == "published",
                GeneratedLesson.is_current.is_(True),
            )
            .limit(12)
        )
        result = []
        for lesson in lessons:
            topic = db.session.get(PublishedSyllabusNode, lesson.topic_id)
            subject = db.session.get(PublishedSyllabusNode, lesson.subject_id)
            if topic:
                result.append(
                    {
                        "topic_id": str(topic.id),
                        "topic": topic.title,
                        "subject": subject.title if subject else "",
                        "question": f"Explain {topic.title} in simple terms.",
                    }
                )
        return result

    def _conversation(self, profile_id: str, conversation_id: str | None) -> DoubtConversation:
        if conversation_id:
            return self._owned_conversation(profile_id, conversation_id)
        conversation = DoubtConversation(
            id=new_uuid(),
            profile_id=str(profile_id),
            title="New doubt",
        )
        db.session.add(conversation)
        db.session.flush()
        return conversation

    def _owned_conversation(self, profile_id: str, conversation_id: str) -> DoubtConversation:
        conversation = db.session.scalar(
            select(DoubtConversation).where(
                DoubtConversation.id == conversation_id,
                DoubtConversation.profile_id == str(profile_id),
                DoubtConversation.deleted_at.is_(None),
            )
        )
        if conversation is None:
            raise NotFoundError("Doubt conversation not found")
        return conversation

    @staticmethod
    def _chunk(**values: Any) -> dict[str, Any]:
        content = str(values["content"])
        digest = hashlib.sha256(
            f"{values['source_type']}:{values['source_id']}:{values['section_key']}:{content}".encode()
        ).hexdigest()
        return {"id": new_uuid(), **values, "content_hash": digest}

    def _retrieve(
        self, query_vector: list[float], subject_id: str | None, topic_id: str | None
    ) -> list[dict[str, Any]]:
        if db.engine.dialect.name == "postgresql":
            result = db.session.execute(
                text(
                    """
                    SELECT c.id, c.source_type, c.source_id, c.lesson_id, c.reference_id,
                           c.subject_id, c.topic_id, c.source_title, c.section_key, c.content,
                           c.page_numbers,
                           (1 - (c.embedding_vector <=> CAST(:embedding AS vector))) AS similarity
                      FROM public.knowledge_chunks c
                      LEFT JOIN public.generated_lessons gl ON gl.id = c.lesson_id
                      LEFT JOIN public.approved_lesson_references ar ON ar.id = c.reference_id
                     WHERE c.embedding_vector IS NOT NULL
                       AND ((c.lesson_id IS NOT NULL AND gl.status = 'published' AND gl.is_current)
                         OR (c.reference_id IS NOT NULL AND ar.is_approved))
                       AND (:subject_id IS NULL OR c.subject_id = CAST(:subject_id AS uuid))
                       AND (:topic_id IS NULL OR c.topic_id = CAST(:topic_id AS uuid))
                     ORDER BY c.embedding_vector <=> CAST(:embedding AS vector)
                     LIMIT 8
                    """
                ),
                {
                    "embedding": "[" + ",".join(f"{value:.8f}" for value in query_vector) + "]",
                    "subject_id": subject_id,
                    "topic_id": topic_id,
                },
            )
            rows = [dict(row._mapping) for row in result]
        else:
            chunks = db.session.scalars(select(KnowledgeChunk))
            rows = []
            for chunk in chunks:
                if subject_id and chunk.subject_id != subject_id:
                    continue
                if topic_id and chunk.topic_id != topic_id:
                    continue
                if chunk.source_type == "lesson":
                    source = db.session.get(GeneratedLesson, chunk.lesson_id)
                    if not source or source.status != "published" or not source.is_current:
                        continue
                else:
                    source = db.session.get(ApprovedLessonReference, chunk.reference_id)
                    if not source or not source.is_approved:
                        continue
                rows.append(
                    {
                        "id": chunk.id,
                        "source_type": chunk.source_type,
                        "source_id": chunk.source_id,
                        "lesson_id": chunk.lesson_id,
                        "reference_id": chunk.reference_id,
                        "subject_id": chunk.subject_id,
                        "topic_id": chunk.topic_id,
                        "source_title": chunk.source_title,
                        "section_key": chunk.section_key,
                        "content": chunk.content,
                        "page_numbers": chunk.page_numbers,
                        "similarity": _cosine(query_vector, chunk.embedding_json or []),
                    }
                )
            rows.sort(key=lambda item: item["similarity"], reverse=True)
            rows = rows[:8]
        return [self._with_citation(item) for item in rows]

    def _with_citation(self, row: dict[str, Any]) -> dict[str, Any]:
        reference_url = None
        if row.get("reference_id"):
            reference = db.session.get(ApprovedLessonReference, row["reference_id"])
            if reference and reference.is_approved:
                reference_url = reference.url
            else:
                return {**row, "similarity": 0, "citation": {}}
        topic = (
            db.session.get(PublishedSyllabusNode, row["topic_id"]) if row.get("topic_id") else None
        )
        subject = (
            db.session.get(PublishedSyllabusNode, row["subject_id"])
            if row.get("subject_id")
            else None
        )
        return {
            **row,
            "citation": {
                "source_type": row["source_type"],
                "source_id": str(row["source_id"]),
                "title": row["source_title"],
                "section": row["section_key"],
                "page_numbers": row.get("page_numbers") or [],
                "url": reference_url,
                "subject_id": str(row["subject_id"]) if row.get("subject_id") else None,
                "subject_name": subject.title if subject else None,
                "topic_id": str(row["topic_id"]) if row.get("topic_id") else None,
                "topic_name": topic.title if topic else None,
            },
        }

    def _generate_answer(
        self, payload: DoubtAskRequest, retrieved: list[dict[str, Any]]
    ) -> GroundedAnswer:
        context = [
            {
                "source_id": item["citation"].get("source_id"),
                "title": item["citation"].get("title"),
                "section": item["citation"].get("section"),
                "pages": item["citation"].get("page_numbers"),
                "subject_id": item["citation"].get("subject_id"),
                "subject": item["citation"].get("subject_name"),
                "topic_id": item["citation"].get("topic_id"),
                "topic": item["citation"].get("topic_name"),
                "text": item["content"],
            }
            for item in retrieved
        ]
        history = []
        conversation_id = payload.conversation_id
        if conversation_id:
            past_messages = db.session.scalars(
                select(DoubtMessage)
                .where(DoubtMessage.conversation_id == conversation_id)
                .order_by(DoubtMessage.created_at.desc())
                .limit(8)
            )
            history = [
                {"role": item.role, "content": item.content[:1500]}
                for item in reversed(list(past_messages))
            ]
        try:
            completion = self._groq().chat.completions.create(
                model=self.settings.groq_doubt_model,
                temperature=0.15,
                max_tokens=3000,
                timeout=self.settings.groq_doubt_timeout_seconds,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a bilingual APPSC Group 2 tutor. Use ONLY the supplied "
                            "approved lesson/reference context for factual claims about APPSC, "
                            "syllabus, history, law, dates, and official facts. Answer in clear "
                            "English and Telugu. If unsupported, say so; do not guess. "
                            "Label examples as explanatory, not official syllabus content. "
                            "Never invent citations, URLs, subject IDs, or topic IDs. "
                            "Use only identifiers from context. Suggest related topics only "
                            "from context names. "
                            "Return JSON matching "
                            "the provided schema."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            "Answer schema:\n"
                            + json.dumps(GroundedAnswer.model_json_schema())
                            + "\nPreferred answer language: "
                            + payload.language
                            + "\nQuestion:\n"
                            + payload.question
                            + "\nApproved retrieved context:\n"
                            + json.dumps(context, ensure_ascii=False)
                            + "\nRecent conversation:\n"
                            + json.dumps(history, ensure_ascii=False)
                        ),
                    },
                ],
            )
            raw = completion.choices[0].message.content
            if not raw:
                raise ValueError("Empty model response")
            answer = GroundedAnswer.model_validate_json(raw)
        except Exception as exc:
            raise ExternalServiceError(
                "The doubt assistant could not generate a grounded answer",
                code="doubt_generation_failed",
            ) from exc

        allowed_nodes = {
            item["citation"].get("topic_id"): item["citation"].get("topic_name")
            for item in retrieved
            if item["citation"]
        }
        allowed_subjects = {
            item["citation"].get("subject_id"): item["citation"].get("subject_name")
            for item in retrieved
            if item["citation"]
        }
        if answer.topic_id not in allowed_nodes:
            answer.topic_id = None
            answer.topic_name = None
        else:
            answer.topic_name = allowed_nodes[answer.topic_id]
        if answer.subject_id not in allowed_subjects:
            answer.subject_id = None
            answer.subject_name = None
        else:
            answer.subject_name = allowed_subjects[answer.subject_id]
        allowed_names = {name for name in allowed_nodes.values() if name}
        answer.related_topics = [name for name in answer.related_topics if name in allowed_names][
            :5
        ]
        return answer
