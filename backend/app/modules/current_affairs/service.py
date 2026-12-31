"""Administrator-controlled current-affairs content and publication workflow."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any, Protocol

from groq import Groq
from sqlalchemy import func, or_, select

from app.common.errors import ConflictError, ExternalServiceError, NotFoundError, ValidationError
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.current_affairs.models import (
    CurrentAffairBookmark,
    CurrentAffairEntry,
    CurrentAffairQuestion,
    CurrentAffairSource,
    CurrentAffairVersion,
)
from app.modules.current_affairs.schemas import (
    CurrentAffairInput,
    GeneratedAffairContent,
)
from app.modules.official_syllabus.models import OfficialSyllabusVersion, PublishedSyllabusNode
from app.modules.teachers.models import new_uuid

WorkflowState = str
ALLOWED_STATES = {"DRAFT", "AI_GENERATED", "UNDER_REVIEW", "VERIFIED", "PUBLISHED", "ARCHIVED"}


class ChatCompletionClient(Protocol):
    chat: Any


def _as_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError("Dates must be valid ISO calendar dates") from exc


class CurrentAffairsService:
    def __init__(self, settings: Settings, client: ChatCompletionClient | None = None) -> None:
        self.settings = settings
        self._client = client

    def _groq(self) -> ChatCompletionClient:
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

    def create(self, payload: CurrentAffairInput, actor_id: str) -> dict[str, Any]:
        subject_id, topic_id = self._normalized_syllabus_link(payload.subject_id, payload.topic_id)
        entry = CurrentAffairEntry(
            id=new_uuid(),
            title=payload.title,
            title_te=payload.title_te,
            summary=payload.summary,
            summary_te=payload.summary_te,
            content=payload.content,
            content_te=payload.content_te,
            category=payload.category,
            relevant_exam="both",
            language="both",
            published_on=_as_date(payload.published_on),
            source_published_on=_as_date(payload.source_published_on),
            appsc_relevance=payload.appsc_relevance,
            subject_id=subject_id,
            topic_id=topic_id,
            source_name=payload.sources[0].publication_name,
            source_url=payload.sources[0].original_url,
            workflow_state="DRAFT",
            status="draft",
            created_by=str(actor_id),
        )
        db.session.add(entry)
        self._replace_related(entry, payload)
        self._record_version(entry, str(actor_id), "created")
        db.session.commit()
        return self.serialize(entry, include_answers=True)

    def update(self, entry_id: str, payload: CurrentAffairInput, actor_id: str) -> dict[str, Any]:
        entry = self._get(entry_id)
        if entry.workflow_state not in {"DRAFT", "AI_GENERATED", "UNDER_REVIEW"}:
            raise ConflictError(
                "Verified or published content cannot be edited; create a new entry"
            )
        self._set_payload(entry, payload)
        entry.workflow_state = "DRAFT"
        entry.status = "draft"
        entry.reviewed_by = None
        entry.verified_by = None
        entry.verified_at = None
        for source in db.session.scalars(
            select(CurrentAffairSource).where(CurrentAffairSource.current_affair_id == entry.id)
        ):
            source.is_verified = False
            source.verified_by = None
            source.verified_at = None
        self._replace_related(entry, payload)
        self._record_version(entry, str(actor_id), "edited")
        db.session.commit()
        return self.serialize(entry, include_answers=True)

    def generate_with_ai(
        self, entry_id: str, source_material: str, actor_id: str
    ) -> dict[str, Any]:
        entry = self._get(entry_id)
        if entry.workflow_state != "DRAFT":
            raise ConflictError("AI preparation is allowed only for a draft")
        material = source_material.strip()
        if not material or len(material) > 20_000:
            raise ValidationError("Provide the original source text (maximum 20,000 characters)")
        prompt = {
            "title": entry.title,
            "category": entry.category,
            "published_on": entry.published_on.isoformat(),
            "source_name": entry.source_name,
            "source_url": entry.source_url,
            "source_published_on": (
                entry.source_published_on.isoformat() if entry.source_published_on else None
            ),
            "source_text": material,
        }
        try:
            completion = self._groq().chat.completions.create(
                model=self.settings.groq_current_affairs_model,
                temperature=0.1,
                max_tokens=5000,
                timeout=self.settings.groq_doubt_timeout_seconds,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Prepare a bilingual English and Telugu APPSC current-affairs draft "
                            "using only supplied source text. Preserve supplied dates and names. "
                            "Do not add events, dates, source titles, or URLs. If a fact is not in "
                            "the source, omit it. Produce exam relevance and practice questions "
                            "whose answers are directly supported by the source. This is an "
                            "unverified draft for human review."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            "Return JSON matching this schema exactly:\n"
                            + json.dumps(GeneratedAffairContent.model_json_schema())
                            + "\nSource record and text:\n"
                            + json.dumps(prompt, ensure_ascii=False)
                        ),
                    },
                ],
            )
            raw = completion.choices[0].message.content
            if not raw:
                raise ValueError("Empty AI response")
            generated = GeneratedAffairContent.model_validate_json(raw)
        except Exception as exc:
            if isinstance(exc, ExternalServiceError | ValidationError):
                raise
            raise ExternalServiceError(
                "Current-affairs AI preparation failed; the draft was not changed",
                code="current_affairs_generation_failed",
            ) from exc

        entry.title = generated.title
        entry.title_te = generated.title_te
        entry.summary = generated.summary
        entry.summary_te = generated.summary_te
        entry.content = generated.content
        entry.content_te = generated.content_te
        entry.appsc_relevance = generated.appsc_relevance
        entry.workflow_state = "AI_GENERATED"
        entry.status = "pending_review"
        source = db.session.scalar(
            select(CurrentAffairSource)
            .where(CurrentAffairSource.current_affair_id == entry.id)
            .order_by(CurrentAffairSource.id)
        )
        if source is not None:
            source.source_excerpt = material
        db.session.query(CurrentAffairQuestion).filter_by(current_affair_id=entry.id).delete()
        for position, question in enumerate(generated.questions):
            db.session.add(self._question(entry.id, question.model_dump(), position))
        self._record_version(entry, str(actor_id), "ai_generated")
        db.session.commit()
        return self.serialize(entry, include_answers=True)

    def transition(
        self, entry_id: str, target: WorkflowState, actor_id: str, comments: str | None = None
    ) -> dict[str, Any]:
        if target not in ALLOWED_STATES:
            raise ValidationError("Unsupported current-affairs workflow state")
        entry = self._get(entry_id)
        transitions = {
            ("DRAFT", "UNDER_REVIEW"),
            ("AI_GENERATED", "UNDER_REVIEW"),
            ("UNDER_REVIEW", "VERIFIED"),
            ("VERIFIED", "PUBLISHED"),
            ("PUBLISHED", "ARCHIVED"),
        }
        if (entry.workflow_state, target) not in transitions:
            raise ConflictError(
                f"Invalid current-affairs transition: {entry.workflow_state} to {target}"
            )
        if target == "UNDER_REVIEW":
            entry.reviewed_by = str(actor_id)
            entry.status = "pending_review"
        elif target == "VERIFIED":
            sources = list(
                db.session.scalars(
                    select(CurrentAffairSource).where(
                        CurrentAffairSource.current_affair_id == entry.id
                    )
                )
            )
            if not sources or not all(
                source.original_url and source.source_published_on for source in sources
            ):
                raise ConflictError(
                    "A source URL and publication date are required before verification"
                )
            if not entry.content or not entry.content_te or not entry.appsc_relevance:
                raise ConflictError("Both language versions and examination relevance are required")
            entry.verified_by = str(actor_id)
            entry.approved_by = str(actor_id)
            entry.verified_at = datetime.now(UTC)
            entry.approved_at = entry.verified_at
            for source in sources:
                source.is_verified = True
                source.verified_by = str(actor_id)
                source.verified_at = entry.verified_at
            entry.status = "approved"
        elif target == "PUBLISHED":
            sources = list(
                db.session.scalars(
                    select(CurrentAffairSource).where(
                        CurrentAffairSource.current_affair_id == entry.id
                    )
                )
            )
            if (
                entry.workflow_state != "VERIFIED"
                or not sources
                or not all(source.is_verified for source in sources)
            ):
                raise ConflictError("Only source-verified current affairs may be published")
            entry.published_by = str(actor_id)
            entry.published_at = datetime.now(UTC)
            entry.status = "published"
        elif target == "ARCHIVED":
            entry.status = "archived"

        entry.workflow_state = target
        self._record_version(entry, str(actor_id), target.lower(), comments)
        db.session.commit()
        return self.serialize(entry, include_answers=True)

    def list_admin(
        self, *, category: str | None = None, state: str | None = None, search: str = ""
    ) -> list[dict[str, Any]]:
        query = select(CurrentAffairEntry).where(CurrentAffairEntry.deleted_at.is_(None))
        if category:
            query = query.where(CurrentAffairEntry.category == category)
        if state:
            query = query.where(CurrentAffairEntry.workflow_state == state)
        if search.strip():
            like = f"%{search.strip()}%"
            query = query.where(
                or_(
                    CurrentAffairEntry.title.ilike(like),
                    CurrentAffairEntry.summary.ilike(like),
                    CurrentAffairEntry.content.ilike(like),
                )
            )
        entries = db.session.scalars(
            query.order_by(
                CurrentAffairEntry.published_on.desc(), CurrentAffairEntry.created_at.desc()
            )
        )
        return [self.serialize(item, include_answers=True) for item in entries]

    def syllabus_options(self) -> dict[str, list[dict[str, str | None]]]:
        current_versions = select(OfficialSyllabusVersion.id).where(
            OfficialSyllabusVersion.is_current.is_(True)
        )
        nodes = list(
            db.session.scalars(
                select(PublishedSyllabusNode)
                .where(PublishedSyllabusNode.version_id.in_(current_versions))
                .order_by(PublishedSyllabusNode.display_order, PublishedSyllabusNode.title)
            )
        )
        subjects = [node for node in nodes if node.node_type == "subject"]
        topics = [node for node in nodes if node.node_type == "topic"]
        return {
            "subjects": [{"id": str(node.id), "title": node.title} for node in subjects],
            "topics": [
                {
                    "id": str(node.id),
                    "title": node.title,
                    "subject_id": self._ancestor_subject_id(
                        node, {str(item.id): item for item in nodes}
                    ),
                }
                for node in topics
            ],
        }

    def list_public(
        self,
        profile_id: str,
        *,
        category: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        search: str = "",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        query = select(CurrentAffairEntry).where(
            CurrentAffairEntry.workflow_state == "PUBLISHED",
            CurrentAffairEntry.deleted_at.is_(None),
        )
        if category:
            query = query.where(CurrentAffairEntry.category == category)
        if start_date:
            query = query.where(CurrentAffairEntry.published_on >= _as_date(start_date))
        if end_date:
            query = query.where(CurrentAffairEntry.published_on <= _as_date(end_date))
        if search.strip():
            like = f"%{search.strip()}%"
            query = query.where(
                or_(
                    CurrentAffairEntry.title.ilike(like),
                    CurrentAffairEntry.title_te.ilike(like),
                    CurrentAffairEntry.summary.ilike(like),
                    CurrentAffairEntry.summary_te.ilike(like),
                    CurrentAffairEntry.content.ilike(like),
                    CurrentAffairEntry.content_te.ilike(like),
                )
            )
        total = db.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.session.scalars(
            query.order_by(CurrentAffairEntry.published_on.desc(), CurrentAffairEntry.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = []
        for entry in rows:
            data = self.serialize(entry, include_answers=False, include_content=False)
            data["is_bookmarked"] = self.is_bookmarked(profile_id, str(entry.id))
            result.append(data)
        return {"items": result, "page": page, "page_size": page_size, "total": total}

    def list_bookmarks(self, profile_id: str) -> list[dict[str, Any]]:
        bookmark_ids = db.session.scalars(
            select(CurrentAffairBookmark.entity_id).where(
                CurrentAffairBookmark.profile_id == str(profile_id),
                CurrentAffairBookmark.entity_type == "current_affair",
            )
        )
        result = []
        for entry_id in bookmark_ids:
            entry = db.session.get(CurrentAffairEntry, entry_id)
            if entry and entry.workflow_state == "PUBLISHED" and entry.deleted_at is None:
                data = self.serialize(entry, include_answers=False, include_content=False)
                data["is_bookmarked"] = True
                result.append(data)
        return result

    def get_public(self, entry_id: str, profile_id: str) -> dict[str, Any]:
        entry = self._get(entry_id)
        if entry.workflow_state != "PUBLISHED" or entry.deleted_at is not None:
            raise NotFoundError("Published current-affairs entry not found")
        data = self.serialize(entry, include_answers=False)
        data["is_bookmarked"] = self.is_bookmarked(profile_id, entry_id)
        return data

    def toggle_bookmark(self, profile_id: str, entry_id: str, saved: bool) -> dict[str, Any]:
        entry = self._get(entry_id)
        if entry.workflow_state != "PUBLISHED":
            raise NotFoundError("Published current-affairs entry not found")
        bookmark = db.session.scalar(
            select(CurrentAffairBookmark).where(
                CurrentAffairBookmark.profile_id == str(profile_id),
                CurrentAffairBookmark.entity_type == "current_affair",
                CurrentAffairBookmark.entity_id == entry.id,
            )
        )
        if saved and bookmark is None:
            db.session.add(
                CurrentAffairBookmark(
                    id=new_uuid(),
                    profile_id=str(profile_id),
                    entity_type="current_affair",
                    entity_id=entry.id,
                )
            )
        elif not saved and bookmark is not None:
            db.session.delete(bookmark)
        db.session.commit()
        return {"current_affair_id": entry_id, "is_bookmarked": saved}

    def submit_quiz(self, entry_id: str, answers: dict[str, str]) -> dict[str, Any]:
        entry = self._get(entry_id)
        if entry.workflow_state != "PUBLISHED":
            raise NotFoundError("Published current-affairs entry not found")
        questions = {
            str(item.id): item
            for item in db.session.scalars(
                select(CurrentAffairQuestion).where(
                    CurrentAffairQuestion.current_affair_id == entry.id
                )
            )
        }
        if not questions:
            raise ConflictError("This current-affairs entry has no practice questions")
        if set(answers) - questions.keys():
            raise ValidationError("One or more question IDs are not part of this article")
        if answers.keys() != questions.keys():
            raise ValidationError("Answer every question before submitting the practice quiz")
        results = []
        correct = 0
        for question_id, question in questions.items():
            chosen = answers.get(question_id)
            is_correct = chosen == question.correct_option_id
            correct += int(is_correct)
            results.append(
                {
                    "question_id": question_id,
                    "selected_option_id": chosen,
                    "correct_option_id": question.correct_option_id,
                    "is_correct": is_correct,
                    "explanation_en": question.explanation_en,
                    "explanation_te": question.explanation_te,
                }
            )
        return {"score": correct, "total": len(questions), "results": results}

    def history(self, entry_id: str) -> list[dict[str, Any]]:
        self._get(entry_id)
        versions = db.session.scalars(
            select(CurrentAffairVersion)
            .where(CurrentAffairVersion.current_affair_id == entry_id)
            .order_by(CurrentAffairVersion.version_number.desc())
        )
        return [
            {
                "version": item.version_number,
                "workflow_state": item.workflow_state,
                "actor_id": str(item.actor_id),
                "action": item.action,
                "comments": item.comments,
                "created_at": item.created_at.isoformat(),
                "snapshot": item.snapshot,
            }
            for item in versions
        ]

    def generate_ai(
        self, payload: CurrentAffairInput, source_material: str, actor_id: str
    ) -> dict[str, Any]:
        created = self.create(payload, actor_id)
        return self.generate_with_ai(created["id"], source_material, actor_id)

    def _get(self, entry_id: str) -> CurrentAffairEntry:
        entry = db.session.get(CurrentAffairEntry, entry_id)
        if entry is None:
            raise NotFoundError("Current-affairs entry not found")
        return entry

    def is_bookmarked(self, profile_id: str, entry_id: str) -> bool:
        return (
            db.session.scalar(
                select(CurrentAffairBookmark.id).where(
                    CurrentAffairBookmark.profile_id == str(profile_id),
                    CurrentAffairBookmark.entity_type == "current_affair",
                    CurrentAffairBookmark.entity_id == entry_id,
                )
            )
            is not None
        )

    def _set_payload(self, entry: CurrentAffairEntry, payload: CurrentAffairInput) -> None:
        for name in (
            "title",
            "title_te",
            "summary",
            "summary_te",
            "content",
            "content_te",
            "category",
            "appsc_relevance",
            "subject_id",
            "topic_id",
        ):
            if name == "subject_id":
                subject_id, topic_id = self._normalized_syllabus_link(
                    payload.subject_id, payload.topic_id
                )
                entry.subject_id = subject_id
                entry.topic_id = topic_id
            elif name != "topic_id":
                setattr(entry, name, getattr(payload, name))
        entry.published_on = _as_date(payload.published_on)
        entry.source_published_on = _as_date(payload.source_published_on)
        entry.source_name = payload.sources[0].publication_name
        entry.source_url = payload.sources[0].original_url

    def _normalized_syllabus_link(
        self, subject_id: str | None, topic_id: str | None
    ) -> tuple[str | None, str | None]:
        current_versions = select(OfficialSyllabusVersion.id).where(
            OfficialSyllabusVersion.is_current.is_(True)
        )
        nodes = list(
            db.session.scalars(
                select(PublishedSyllabusNode).where(
                    PublishedSyllabusNode.version_id.in_(current_versions)
                )
            )
        )
        node_by_id = {str(node.id): node for node in nodes}
        subject = node_by_id.get(subject_id) if subject_id else None
        topic = node_by_id.get(topic_id) if topic_id else None
        if subject_id and (subject is None or subject.node_type != "subject"):
            raise ValidationError("Related subject must belong to the active approved syllabus")
        if topic_id and (topic is None or topic.node_type != "topic"):
            raise ValidationError("Related topic must belong to the active approved syllabus")
        if topic:
            topic_subject_id = self._ancestor_subject_id(topic, node_by_id)
            if subject_id and topic_subject_id != subject_id:
                raise ValidationError("Related topic does not belong to the selected subject")
            subject_id = topic_subject_id
        return subject_id, topic_id

    @staticmethod
    def _ancestor_subject_id(
        node: PublishedSyllabusNode, node_by_id: dict[str, PublishedSyllabusNode]
    ) -> str | None:
        parent_id = str(node.parent_id) if node.parent_id else None
        while parent_id:
            parent = node_by_id.get(parent_id)
            if parent is None:
                return None
            if parent.node_type == "subject":
                return str(parent.id)
            parent_id = str(parent.parent_id) if parent.parent_id else None
        return None

    def _replace_related(self, entry: CurrentAffairEntry, payload: CurrentAffairInput) -> None:
        if db.session.get(CurrentAffairEntry, entry.id) is not None:
            db.session.query(CurrentAffairSource).filter_by(current_affair_id=entry.id).delete()
            db.session.query(CurrentAffairQuestion).filter_by(current_affair_id=entry.id).delete()
        for source in payload.sources:
            db.session.add(
                CurrentAffairSource(
                    id=new_uuid(),
                    current_affair_id=entry.id,
                    publication_name=source.publication_name,
                    original_url=source.original_url,
                    source_published_on=_as_date(source.source_published_on),
                )
            )
        for position, question in enumerate(payload.questions):
            db.session.add(self._question(entry.id, question.model_dump(), position))

    @staticmethod
    def _question(entry_id: str, value: dict[str, Any], position: int) -> CurrentAffairQuestion:
        return CurrentAffairQuestion(
            id=new_uuid(),
            current_affair_id=entry_id,
            question=value["question"],
            question_te=value["question_te"],
            options=value["options"],
            correct_option_id=value["correct_option_id"],
            explanation_en=value["explanation_en"],
            explanation_te=value["explanation_te"],
            position=position,
        )

    def _record_version(
        self,
        entry: CurrentAffairEntry,
        actor_id: str,
        action: str,
        comments: str | None = None,
    ) -> None:
        last_version = (
            db.session.scalar(
                select(func.max(CurrentAffairVersion.version_number)).where(
                    CurrentAffairVersion.current_affair_id == entry.id
                )
            )
            or 0
        )
        snapshot = self.serialize(entry, include_answers=True)
        db.session.add(
            CurrentAffairVersion(
                id=new_uuid(),
                current_affair_id=entry.id,
                version_number=int(last_version) + 1,
                snapshot=snapshot,
                workflow_state=entry.workflow_state,
                actor_id=str(actor_id),
                action=action,
                comments=comments,
            )
        )

    def serialize(
        self,
        entry: CurrentAffairEntry,
        *,
        include_answers: bool,
        include_content: bool = True,
    ) -> dict[str, Any]:
        sources = db.session.scalars(
            select(CurrentAffairSource)
            .where(CurrentAffairSource.current_affair_id == entry.id)
            .order_by(CurrentAffairSource.id)
        )
        questions = db.session.scalars(
            select(CurrentAffairQuestion)
            .where(CurrentAffairQuestion.current_affair_id == entry.id)
            .order_by(CurrentAffairQuestion.position, CurrentAffairQuestion.id)
        )
        subject = (
            db.session.get(PublishedSyllabusNode, entry.subject_id) if entry.subject_id else None
        )
        topic = db.session.get(PublishedSyllabusNode, entry.topic_id) if entry.topic_id else None
        data: dict[str, Any] = {
            "id": str(entry.id),
            "title": entry.title,
            "title_te": entry.title_te,
            "summary": entry.summary,
            "summary_te": entry.summary_te,
            "published_on": entry.published_on.isoformat(),
            "category": entry.category,
            "appsc_relevance": entry.appsc_relevance,
            "subject_id": str(entry.subject_id) if entry.subject_id else None,
            "topic_id": str(entry.topic_id) if entry.topic_id else None,
            "subject_title": subject.title if subject else None,
            "topic_title": topic.title if topic else None,
            "source_published_on": entry.source_published_on.isoformat()
            if entry.source_published_on
            else None,
            "sources": [
                {
                    "id": str(source.id),
                    "publication_name": source.publication_name,
                    "original_url": source.original_url,
                    "source_published_on": source.source_published_on.isoformat(),
                    "is_verified": source.is_verified,
                    **({"source_excerpt": source.source_excerpt} if include_answers else {}),
                }
                for source in sources
            ],
            "workflow_state": entry.workflow_state,
            "created_by": str(entry.created_by) if entry.created_by is not None else None,
            "reviewed_by": str(entry.reviewed_by) if entry.reviewed_by is not None else None,
            "verified_by": str(entry.verified_by) if entry.verified_by is not None else None,
            "published_by": str(entry.published_by) if entry.published_by is not None else None,
            "verified_at": entry.verified_at.isoformat() if entry.verified_at else None,
            "published_at": entry.published_at.isoformat() if entry.published_at else None,
            "questions": [
                {
                    "id": str(item.id),
                    "question": item.question,
                    "question_te": item.question_te,
                    "options": item.options,
                    **(
                        {
                            "correct_option_id": item.correct_option_id,
                            "explanation_en": item.explanation_en,
                            "explanation_te": item.explanation_te,
                        }
                        if include_answers
                        else {}
                    ),
                }
                for item in questions
            ],
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
            "updated_at": entry.updated_at.isoformat() if entry.updated_at else None,
        }
        if include_content:
            data.update({"content": entry.content, "content_te": entry.content_te})
        return data
