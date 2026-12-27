"""Data-access layer for official notification extraction."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select

from app.extensions.database import db
from app.modules.official_syllabus.models import (
    ExtractionRun,
    ExtractionWarning,
    OfficialNotification,
    OfficialNotificationPage,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    SyllabusNode,
)


class NotificationRepository:
    """Encapsulates all persistence operations for extraction drafts and versions."""

    @staticmethod
    def get_notification(notification_id: str) -> OfficialNotification | None:
        return db.session.get(OfficialNotification, notification_id)

    @staticmethod
    def get_document(notification_id: str) -> OfficialNotification | None:
        return db.session.get(OfficialNotification, notification_id)

    @staticmethod
    def list_notifications() -> list[OfficialNotification]:
        return list(
            db.session.scalars(
                select(OfficialNotification).order_by(OfficialNotification.created_at.desc())
            )
        )

    @staticmethod
    def get_pages(notification_id: str) -> list[OfficialNotificationPage]:
        return list(
            db.session.scalars(
                select(OfficialNotificationPage)
                .where(OfficialNotificationPage.notification_id == notification_id)
                .order_by(OfficialNotificationPage.page_number)
            )
        )

    @staticmethod
    def replace_pages(
        notification_id: str, pages: list[dict[str, Any]]
    ) -> list[OfficialNotificationPage]:
        db.session.execute(
            delete(OfficialNotificationPage).where(
                OfficialNotificationPage.notification_id == notification_id
            )
        )
        entities = [
            OfficialNotificationPage(
                notification_id=notification_id,
                page_number=page["page_number"],
                raw_text=page["raw_text"],
                normalized_text=page["normalized_text"],
                extraction_method=page["extraction_method"],
                is_readable=page["is_readable"],
                char_count=page["char_count"],
                warnings=list(page["warnings"]),
            )
            for page in pages
        ]
        db.session.add_all(entities)
        db.session.flush()
        return entities

    @staticmethod
    def add_run(run: ExtractionRun) -> ExtractionRun:
        db.session.add(run)
        db.session.flush()
        return run

    @staticmethod
    def list_runs(notification_id: str) -> list[ExtractionRun]:
        return list(
            db.session.scalars(
                select(ExtractionRun)
                .where(ExtractionRun.notification_id == notification_id)
                .order_by(ExtractionRun.started_at.desc())
            )
        )

    @staticmethod
    def get_nodes(notification_id: str) -> list[SyllabusNode]:
        return list(
            db.session.scalars(
                select(SyllabusNode)
                .where(SyllabusNode.notification_id == notification_id)
                .order_by(SyllabusNode.display_order, SyllabusNode.code)
            )
        )

    @staticmethod
    def replace_nodes(notification_id: str, nodes: list[dict[str, Any]]) -> list[SyllabusNode]:
        db.session.execute(
            delete(SyllabusNode).where(SyllabusNode.notification_id == notification_id)
        )
        db.session.flush()
        entities = [
            SyllabusNode(
                id=node.get("id"),
                notification_id=notification_id,
                parent_id=node.get("parent_id"),
                node_type=node["node_type"],
                code=node["code"],
                title=node["title"],
                official_wording=node["official_wording"],
                source_pages=list(node.get("source_pages") or []),
                source_excerpt=node.get("source_excerpt") or "",
                display_order=node.get("display_order", 0),
                marks=node.get("marks"),
                duration_minutes=node.get("duration_minutes"),
                negative_marking=node.get("negative_marking"),
                node_metadata=node.get("metadata"),
                is_ambiguous=bool(node.get("is_ambiguous", False)),
                ambiguity_note=node.get("ambiguity_note"),
            )
            for node in nodes
        ]
        db.session.add_all(entities)
        db.session.flush()
        return entities

    @staticmethod
    def get_warnings(notification_id: str) -> list[ExtractionWarning]:
        return list(
            db.session.scalars(
                select(ExtractionWarning)
                .where(ExtractionWarning.notification_id == notification_id)
                .order_by(ExtractionWarning.created_at, ExtractionWarning.code)
            )
        )

    @staticmethod
    def replace_warnings(
        notification_id: str,
        warnings: list[dict[str, Any]],
        resolved_keys: set[tuple[str, str | None, str]],
    ) -> list[ExtractionWarning]:
        existing = NotificationRepository.get_warnings(notification_id)
        resolved_by_key: set[tuple[str, str | None, str]] = {
            (w.code, str(w.node_id) if w.node_id else None, w.message)
            for w in existing
            if w.is_resolved
        }
        db.session.execute(
            delete(ExtractionWarning).where(
                ExtractionWarning.notification_id == notification_id,
                ExtractionWarning.is_resolved.is_(False),
            )
        )
        entities: list[ExtractionWarning] = []
        for warning in warnings:
            key = (warning["code"], warning.get("node_id"), warning["message"])
            if key in resolved_keys or key in resolved_by_key:
                continue
            entities.append(
                ExtractionWarning(
                    notification_id=notification_id,
                    severity=warning["severity"],
                    code=warning["code"],
                    message=warning["message"],
                    page_numbers=list(warning.get("page_numbers") or []),
                    node_id=warning.get("node_id"),
                    is_resolved=False,
                )
            )
        db.session.add_all(entities)
        db.session.flush()
        return entities

    @staticmethod
    def resolve_warnings(notification_id: str, warning_ids: list[str], user_id: str) -> None:
        if not warning_ids:
            return
        for warning in NotificationRepository.get_warnings(notification_id):
            if str(warning.id) in set(warning_ids):
                warning.is_resolved = True
                warning.resolved_by = str(user_id)
        db.session.flush()

    @staticmethod
    def list_versions() -> list[OfficialSyllabusVersion]:
        return list(
            db.session.scalars(
                select(OfficialSyllabusVersion).order_by(OfficialSyllabusVersion.published_at.desc())
            )
        )

    @staticmethod
    def get_current_version() -> OfficialSyllabusVersion | None:
        return db.session.scalar(
            select(OfficialSyllabusVersion).where(OfficialSyllabusVersion.is_current.is_(True))
        )

    @staticmethod
    def get_published_nodes(version_id: str) -> list[PublishedSyllabusNode]:
        return list(
            db.session.scalars(
                select(PublishedSyllabusNode)
                .where(PublishedSyllabusNode.version_id == version_id)
                .order_by(PublishedSyllabusNode.display_order, PublishedSyllabusNode.code)
            )
        )

    @staticmethod
    def other_node_owns_id(notification_id: str, node_id: str) -> bool:
        node = db.session.get(SyllabusNode, node_id)
        return node is not None and node.notification_id != notification_id
