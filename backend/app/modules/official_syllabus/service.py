"""Application service for official APPSC notification extraction and approval.

No business logic lives in route handlers. All workflow steps (validation, private storage,
PDF extraction, OCR fallback, structured classification, clause verification, human review,
approval and version management) are coordinated here.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.common.errors import ConflictError, ExternalServiceError, NotFoundError, ValidationError
from app.config.settings import Settings
from app.modules.official_syllabus.canonical_mirror import mirror_approved_syllabus
from app.modules.official_syllabus.classifier import (
    ClassificationError,
    SyllabusClassifier,
    get_classifier,
)
from app.modules.official_syllabus.models import (
    ExtractionRun,
    OfficialNotification,
    OfficialSyllabusVersion,
    PublishedSyllabusNode,
    SyllabusNode,
    new_uuid,
)
from app.modules.official_syllabus.pdf_processor import (
    extract_pages,
    normalize_for_match,
    sha256_hex,
    validate_pdf_upload,
)
from app.modules.official_syllabus.repository import NotificationRepository
from app.modules.official_syllabus.schemas import (
    ApprovalRequest,
    ExtractedSyllabus,
    SyllabusEditRequest,
    flatten_extracted,
)
from app.modules.official_syllabus.storage import PrivateDocumentStorage, get_storage
from app.modules.official_syllabus.validator import (
    deduplicate_warnings,
    make_warning,
    validate_clauses_and_coverage,
    validate_hierarchy_structure,
    validate_metadata_and_rules,
)

ClassifierFactory = Callable[[Settings], SyllabusClassifier | None]

NODE_DEPTH: dict[str, int] = {
    "stage": 0,
    "paper": 1,
    "subject": 2,
    "unit": 3,
    "topic": 4,
    "subtopic": 5,
}


def _serialize_notification(item: OfficialNotification) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "notification_number": item.notification_number,
        "notification_date": item.notification_date.isoformat() if item.notification_date else None,
        "examination_name": item.examination_name,
        "exam_year": item.exam_year,
        "issuing_authority": item.issuing_authority,
        "title": item.title,
        "original_filename": item.original_filename,
        "file_size_bytes": item.file_size_bytes,
        "file_sha256": item.file_sha256,
        "page_count": item.page_count,
        "status": item.status,
        "revision_of_id": str(item.revision_of_id) if item.revision_of_id else None,
        "rejection_reason": item.rejection_reason,
        "uploaded_by": str(item.uploaded_by),
        "reviewed_by": str(item.reviewed_by) if item.reviewed_by else None,
        "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def _serialize_node(node: SyllabusNode | PublishedSyllabusNode) -> dict[str, Any]:
    return {
        "id": str(node.id),
        "parent_id": str(node.parent_id) if node.parent_id else None,
        "node_type": node.node_type,
        "code": node.code,
        "title": node.title,
        "official_wording": node.official_wording,
        "source_pages": list(node.source_pages or []),
        "source_excerpt": node.source_excerpt or "",
        "display_order": node.display_order,
        "marks": float(node.marks) if node.marks is not None else None,
        "duration_minutes": node.duration_minutes,
        "negative_marking": node.negative_marking,
        "metadata": node.node_metadata,
        "is_ambiguous": bool(node.is_ambiguous),
        "ambiguity_note": node.ambiguity_note,
    }


def _build_tree(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    children: dict[str | None, list[dict[str, Any]]] = {}
    for node in nodes:
        children.setdefault(node["parent_id"], []).append({**node, "children": []})
    for siblings in children.values():
        siblings.sort(key=lambda item: (item["display_order"], item["code"]))
    roots = children.get(None, [])
    stack = list(roots)
    while stack:
        node = stack.pop()
        node["children"] = children.get(node["id"], [])
        stack.extend(node["children"])
    return roots


def _node_dicts(nodes: list[SyllabusNode | PublishedSyllabusNode]) -> list[dict[str, Any]]:
    return [_serialize_node(node) for node in nodes]


class NotificationExtractionService:
    def __init__(
        self,
        settings: Settings,
        storage: PrivateDocumentStorage | None = None,
        classifier_factory: ClassifierFactory | None = None,
    ) -> None:
        self.settings = settings
        self.storage = storage or get_storage(settings)
        self._classifier_factory = classifier_factory or get_classifier
        self.repo = NotificationRepository()

    # ------------------------------------------------------------------ upload
    def upload(
        self,
        filename: str,
        data: bytes,
        uploaded_by: str,
        *,
        revision_of_id: str | None = None,
    ) -> dict[str, Any]:
        validate_pdf_upload(filename, data, self.settings)
        notification_id = new_uuid()

        revision_of: OfficialNotification | None = None
        if revision_of_id:
            revision_of = self.repo.get_notification(revision_of_id)
            if revision_of is None:
                raise NotFoundError("Revised notification not found", code="revision_not_found")

        bucket, path = self.storage.upload(notification_id, filename, data)
        title = Path(filename).stem.replace("_", " ").strip() or "APPSC Group 2 Notification"
        notification = OfficialNotification(
            id=notification_id,
            title=title,
            original_filename=Path(filename).name,
            storage_bucket=bucket,
            storage_path=path,
            file_size_bytes=len(data),
            file_sha256=sha256_hex(data),
            status="uploaded",
            uploaded_by=str(uploaded_by),
            revision_of_id=str(revision_of.id) if revision_of else None,
        )
        from app.extensions.database import db

        db.session.add(notification)
        db.session.commit()
        return _serialize_notification(notification)

    def get_document(self, notification_id: str) -> tuple[bytes, str]:
        notification = self._require_notification(notification_id)
        data = self.storage.download(notification.storage_bucket, notification.storage_path)
        if sha256_hex(data) != notification.file_sha256:
            raise ConflictError(
                "Stored PDF checksum does not match the uploaded original",
                code="document_integrity_error",
            )
        return data, notification.original_filename

    # ---------------------------------------------------------------- extract
    def extract(self, notification_id: str) -> dict[str, Any]:
        from app.extensions.database import db

        notification = self._require_notification(notification_id)
        if notification.status == "approved":
            raise ConflictError(
                "Approved syllabi are immutable; upload a revised notification "
                "to create a new version",
                code="already_approved",
            )

        run = ExtractionRun(
            notification_id=str(notification.id),
            status="running",
            stage="loading_document",
            progress_percent=5,
        )
        self.repo.add_run(run)
        notification.status = "extracting"
        db.session.commit()
        page_dicts: list[dict[str, Any]] = []

        try:
            data, _ = self.get_document(str(notification.id))
            run.stage = "extracting_text"
            run.progress_percent = 20
            db.session.commit()

            pages = extract_pages(data, self.settings)
            stored_pages = self.repo.replace_pages(
                str(notification.id), [page.__dict__ for page in pages]
            )
            notification.page_count = len(pages)
            run.pages_processed = len(pages)
            run.stage = "verifying_pages"
            run.progress_percent = 40
            db.session.commit()

            page_dicts = [
                {
                    "page_number": page.page_number,
                    "raw_text": page.raw_text,
                    "normalized_text": page.normalized_text,
                    "extraction_method": page.extraction_method,
                    "is_readable": page.is_readable,
                    "warnings": page.warnings,
                }
                for page in stored_pages
            ]
            classifier = self._classifier_factory(self.settings)
            if classifier is None:
                raise ClassificationError("GROQ_API_KEY is not configured for classification")
            run.classifier_model = classifier.model_name
            run.stage = "classifying_syllabus"
            run.progress_percent = 65
            db.session.commit()

            extracted = classifier.classify(page_dicts)
            run.stage = "validating_clauses"
            run.progress_percent = 85
            db.session.commit()

            self._persist_extraction(notification, extracted, page_dicts)

            run.status = "completed"
            run.stage = "completed"
            run.progress_percent = 100
            run.completed_at = datetime.now(UTC)
            run.summary = {
                "pages": len(page_dicts),
                "nodes": len(self.repo.get_nodes(str(notification.id))),
                "warnings": len(self.repo.get_warnings(str(notification.id))),
            }
            db.session.commit()
            return self.get_preview(str(notification.id))
        except Exception as exc:
            db.session.rollback()
            notification = self._require_notification(notification_id)
            failed_run = db.session.get(ExtractionRun, run.id)
            if failed_run is not None:
                failed_run.status = "failed"
                failed_run.stage = "failed"
                failed_run.error_message = str(exc)[:1000]
                failed_run.completed_at = datetime.now(UTC)
            warning = make_warning(
                "extraction_failed",
                f"Extraction failed: {exc}. Review extracted page text or retry "
                "classified extraction.",
                "critical",
            )
            page_warnings = (
                validate_clauses_and_coverage([], page_dicts) if page_dicts else []
            )
            self.repo.replace_warnings(
                str(notification.id), deduplicate_warnings([warning, *page_warnings]), set()
            )
            notification.status = "needs_review"
            db.session.commit()
            if isinstance(exc, ClassificationError | ExternalServiceError | ValidationError):
                raise
            raise ExternalServiceError(f"Extraction failed: {exc}") from exc

    def _persist_extraction(
        self,
        notification: OfficialNotification,
        extracted: ExtractedSyllabus,
        pages: list[dict[str, Any]],
    ) -> None:
        from app.extensions.database import db

        flat = flatten_extracted(extracted)
        codes_to_ids: dict[str, str] = {}
        parent_codes: dict[str, str] = {}
        nodes_to_insert: list[dict[str, Any]] = []
        for entry in flat:
            node_id = new_uuid()
            codes_to_ids[entry["code"]] = node_id
            parent_code = entry.pop("parent_code")
            parent_codes[node_id] = parent_code
            entry["id"] = node_id
            entry["parent_id"] = None
            nodes_to_insert.append(entry)
        for node in nodes_to_insert:
            parent_code = parent_codes[node["id"]]
            node["parent_id"] = codes_to_ids.get(parent_code) if parent_code else None

        self.repo.replace_nodes(str(notification.id), nodes_to_insert)
        draft_nodes = _node_dicts(self.repo.get_nodes(str(notification.id)))

        warnings = validate_clauses_and_coverage(draft_nodes, pages)
        metadata = {
            "notification_number": extracted.notification_number
            or notification.notification_number,
            "notification_date": extracted.notification_date,
            "examination_name": extracted.examination_name,
            "metadata_source_pages": extracted.metadata_source_pages,
        }
        warnings.extend(validate_metadata_and_rules(metadata, draft_nodes))
        for flag in extracted.ambiguity_flags:
            warnings.append(
                make_warning(
                    "classifier_ambiguity",
                    flag.description,
                    flag.severity,
                    page_numbers=flag.page_numbers,
                )
            )
        deduped = deduplicate_warnings(warnings)
        self.repo.replace_warnings(str(notification.id), deduped, set())

        notification.notification_number = extracted.notification_number
        notification.notification_date = extracted.notification_date
        notification.examination_name = extracted.examination_name
        notification.exam_year = extracted.exam_year
        notification.issuing_authority = extracted.issuing_authority or "APPSC"
        notification.status = "needs_review"
        db.session.flush()

    # ----------------------------------------------------------------- preview
    def get_preview(self, notification_id: str) -> dict[str, Any]:
        notification = self._require_notification(notification_id)
        pages = [
            {
                "page_number": page.page_number,
                "extraction_method": page.extraction_method,
                "is_readable": bool(
                    page.is_readable or (page.manual_transcription or "").strip()
                ),
                "char_count": len((page.manual_transcription or page.raw_text).strip()),
                "warnings": list(page.warnings or []),
                "text": page.manual_transcription or page.raw_text,
                "is_manually_transcribed": page.manual_transcription is not None,
            }
            for page in self.repo.get_pages(str(notification.id))
        ]
        nodes = _node_dicts(self.repo.get_nodes(str(notification.id)))
        warnings = [
            {
                "id": str(warning.id),
                "severity": warning.severity,
                "code": warning.code,
                "message": warning.message,
                "page_numbers": list(warning.page_numbers or []),
                "node_id": str(warning.node_id) if warning.node_id else None,
                "is_resolved": bool(warning.is_resolved),
                "resolved_by": str(warning.resolved_by) if warning.resolved_by else None,
            }
            for warning in self.repo.get_warnings(str(notification.id))
        ]
        runs = [
            {
                "id": str(run.id),
                "status": run.status,
                "stage": run.stage,
                "progress_percent": run.progress_percent,
                "classifier_model": run.classifier_model,
                "pages_processed": run.pages_processed,
                "error_message": run.error_message,
                "summary": run.summary,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            }
            for run in self.repo.list_runs(str(notification.id))
        ]
        signed_url = self.storage.signed_url(
            notification.storage_bucket, notification.storage_path
        )
        document_url = signed_url or (
            f"/api/v1/admin/notifications/{notification.id}/document"
        )
        return {
            "notification": _serialize_notification(notification),
            "document_url": document_url,
            "pages": pages,
            "nodes": nodes,
            "hierarchy": _build_tree(nodes),
            "warnings": warnings,
            "extraction_runs": runs,
            "version_history": [
                self._serialize_version(version)
                for version in self.repo.list_versions()
                if str(version.notification_id) == str(notification.id)
                or (
                    notification.notification_number is not None
                    and version.notification_number == notification.notification_number
                )
            ],
        }

    # --------------------------------------------------------------- admin edit
    def update_syllabus(
        self,
        notification_id: str,
        payload: SyllabusEditRequest,
        reviewer_id: str,
    ) -> dict[str, Any]:
        from app.extensions.database import db

        notification = self._require_notification(notification_id)
        if notification.status == "approved":
            raise ConflictError(
                "Approved syllabus cannot be edited; upload a revised notification instead",
                code="already_approved",
            )
        pages = self.repo.get_pages(str(notification.id))
        if not pages:
            raise ValidationError(
                "Extract the PDF before editing the syllabus", code="not_extracted"
            )
        pages_by_number = {page.page_number: page for page in pages}
        for transcription in payload.manual_transcriptions:
            page = pages_by_number.get(transcription.page_number)
            if page is None:
                raise ValidationError(
                    f"Page {transcription.page_number} is outside the extracted document",
                    code="page_out_of_range",
                )
            page.manual_transcription = transcription.text or None
        db.session.flush()
        page_count = max(page.page_number for page in pages)

        node_dicts = [node.model_dump(exclude_none=False) for node in payload.nodes]
        for node in node_dicts:
            if node.get("id") and self.repo.other_node_owns_id(
                str(notification.id), str(node["id"])
            ):
                raise ValidationError(
                    f"Node id {node['id']} belongs to another notification",
                    code="invalid_node_id",
                )
        validate_hierarchy_structure(node_dicts, page_count)

        resolved_ids = set(payload.acknowledge_warning_ids)
        existing_warnings = self.repo.get_warnings(str(notification.id))
        warnings_by_id = {str(warning.id): warning for warning in existing_warnings}
        unknown_ids = resolved_ids - warnings_by_id.keys()
        if unknown_ids:
            raise ValidationError(
                "One or more warnings do not belong to this notification",
                code="invalid_warning_id",
                details={"warning_ids": sorted(unknown_ids)},
            )
        critical_ids = sorted(
            warning_id
            for warning_id in resolved_ids
            if warnings_by_id[warning_id].severity == "critical"
        )
        if critical_ids:
            raise ValidationError(
                "Critical warnings must be corrected in the syllabus; they cannot be acknowledged",
                code="critical_warning_requires_correction",
                details={"warning_ids": critical_ids},
            )
        self.repo.resolve_warnings(str(notification.id), list(resolved_ids), str(reviewer_id))
        resolved_keys = {
            (w.code, str(w.node_id) if w.node_id else None, w.message)
            for w in existing_warnings
            if w.is_resolved
        }

        self.repo.replace_nodes(str(notification.id), node_dicts)
        draft_nodes = _node_dicts(self.repo.get_nodes(str(notification.id)))
        page_dicts = [
            {
                "page_number": p.page_number,
                "raw_text": p.manual_transcription or p.raw_text,
                "normalized_text": normalize_for_match(p.manual_transcription)
                if p.manual_transcription
                else p.normalized_text,
                "is_readable": bool(p.is_readable or (p.manual_transcription or "").strip()),
                "warnings": list(p.warnings or []),
            }
            for p in pages
        ]
        warnings = validate_clauses_and_coverage(draft_nodes, page_dicts)
        metadata = {
            "notification_number": payload.notification_number or notification.notification_number,
            "notification_date": payload.notification_date or notification.notification_date,
            "examination_name": payload.examination_name or notification.examination_name,
        }
        warnings.extend(validate_metadata_and_rules(metadata, draft_nodes))
        self.repo.replace_warnings(
            str(notification.id), deduplicate_warnings(warnings), resolved_keys
        )

        if payload.notification_number is not None:
            notification.notification_number = payload.notification_number
        if payload.notification_date is not None:
            notification.notification_date = payload.notification_date
        if payload.examination_name is not None:
            notification.examination_name = payload.examination_name
        if payload.exam_year is not None:
            notification.exam_year = payload.exam_year
        if notification.status in ("uploaded", "extracting", "extracted"):
            notification.status = "needs_review"
        db.session.commit()
        return self.get_preview(str(notification.id))

    # -------------------------------------------------------------- approval
    def approve(
        self,
        notification_id: str,
        request: ApprovalRequest,
        reviewer_id: str,
    ) -> dict[str, Any]:
        from app.extensions.database import db

        notification = self._require_notification(notification_id)
        if notification.status == "approved":
            raise ConflictError(
                "This notification has already been approved", code="already_approved"
            )
        if notification.status == "rejected":
            raise ConflictError(
                "This extraction was rejected; re-extract before approval", code="rejected"
            )
        if not request.verified:
            raise ValidationError(
                "Human verification is required before approval", code="verification_required"
            )
        warnings = [
            w
            for w in self.repo.get_warnings(str(notification.id))
            if not w.is_resolved
        ]
        if warnings:
            raise ConflictError(
                "Resolve or acknowledge all extraction warnings before approval",
                code="unresolved_warnings",
                details={
                    "warnings": [
                        {
                            "id": str(w.id),
                            "code": w.code,
                            "severity": w.severity,
                            "message": w.message,
                        }
                        for w in warnings
                    ],
                    "critical": any(w.severity == "critical" for w in warnings),
                },
            )
        nodes = _node_dicts(self.repo.get_nodes(str(notification.id)))
        validate_hierarchy_structure(nodes, notification.page_count or 1)
        if not nodes:
            raise ConflictError("Cannot approve an empty syllabus", code="empty_hierarchy")

        version_code = self._next_version_code(notification)
        now = datetime.now(UTC)
        negative_marking_rules = [
            {"paper_code": n["code"], "rule": n["negative_marking"]}
            for n in nodes
            if n["node_type"] == "paper" and n.get("negative_marking")
        ]
        version = OfficialSyllabusVersion(
            version_code=version_code,
            notification_id=str(notification.id),
            title=notification.examination_name or notification.title,
            notification_number=notification.notification_number,
            notification_date=notification.notification_date,
            examination_name=notification.examination_name,
            exam_year=notification.exam_year,
            negative_marking_rules=negative_marking_rules,
            status="approved",
            is_current=True,
            approved_by=str(reviewer_id),
            approved_at=now,
            published_at=now,
        )
        previous = self.repo.get_current_version()
        if previous is not None:
            previous.is_current = False
            previous.status = "archived"
        db.session.add(version)
        db.session.flush()

        published_nodes = [
            PublishedSyllabusNode(
                id=str(node["id"]),
                version_id=str(version.id),
                parent_id=node["parent_id"],
                node_type=node["node_type"],
                code=node["code"],
                title=node["title"],
                official_wording=node["official_wording"],
                source_pages=list(node["source_pages"] or []),
                source_excerpt=node["source_excerpt"] or "",
                display_order=node["display_order"],
                marks=node["marks"],
                duration_minutes=node["duration_minutes"],
                negative_marking=node["negative_marking"],
                node_metadata=node["metadata"],
                is_ambiguous=bool(node["is_ambiguous"]),
                ambiguity_note=node["ambiguity_note"],
            )
            for node in nodes
        ]
        # PostgreSQL enforces the parent FK immediately, so insert level by level.
        for depth in range(6):
            level = [
                item
                for item in published_nodes
                if NODE_DEPTH.get(item.node_type, 99) == depth
            ]
            if level:
                db.session.add_all(level)
                db.session.flush()

        mirror_approved_syllabus(version, published_nodes, str(reviewer_id))

        notification.status = "approved"
        notification.reviewed_by = str(reviewer_id)
        notification.reviewed_at = now
        notification.rejection_reason = None
        db.session.commit()
        return {
            "version": self._serialize_version(version),
            "notification": _serialize_notification(notification),
            "published_node_count": len(published_nodes),
        }

    def reject(self, notification_id: str, reason: str, reviewer_id: str) -> dict[str, Any]:
        from app.extensions.database import db

        notification = self._require_notification(notification_id)
        if notification.status == "approved":
            raise ConflictError("Approved syllabus cannot be rejected", code="already_approved")
        notification.status = "rejected"
        notification.rejection_reason = reason
        notification.reviewed_by = str(reviewer_id)
        notification.reviewed_at = datetime.now(UTC)
        db.session.commit()
        return _serialize_notification(notification)

    # ---------------------------------------------------------- active syllabus
    def get_active_syllabus(self) -> dict[str, Any]:
        version = self.repo.get_current_version()
        if version is None:
            return {
                "version": None,
                "hierarchy": [],
                "negative_marking_rules": [],
                "published_at": None,
            }
        nodes = _node_dicts(self.repo.get_published_nodes(str(version.id)))
        return {
            "version": self._serialize_version(version),
            "hierarchy": _build_tree(nodes),
            "negative_marking_rules": list(version.negative_marking_rules or []),
            "published_at": version.published_at.isoformat() if version.published_at else None,
        }

    # --------------------------------------------------------------- helpers
    def _require_notification(self, notification_id: str) -> OfficialNotification:
        notification = self.repo.get_notification(notification_id)
        if notification is None:
            raise NotFoundError("Official notification not found", code="notification_not_found")
        return notification

    def _next_version_code(self, notification: OfficialNotification) -> str:
        number = re.sub(r"[^A-Za-z0-9]+", "-", notification.notification_number or "").strip("-")
        suffix = number.upper()[:32] if number else datetime.now(UTC).strftime("%Y%m%d")
        candidate = f"APPSC-G2-{suffix}"
        existing = {v.version_code for v in self.repo.list_versions()}
        if candidate not in existing:
            return candidate
        for ordinal in range(2, 1000):
            numbered = f"{candidate}-V{ordinal}"
            if numbered not in existing:
                return numbered
        raise ConflictError("Unable to allocate a unique syllabus version code")

    @staticmethod
    def _serialize_version(version: OfficialSyllabusVersion) -> dict[str, Any]:
        return {
            "id": str(version.id),
            "version_code": version.version_code,
            "notification_id": str(version.notification_id),
            "title": version.title,
            "notification_number": version.notification_number,
            "notification_date": version.notification_date.isoformat()
            if version.notification_date
            else None,
            "examination_name": version.examination_name,
            "exam_year": version.exam_year,
            "negative_marking_rules": list(version.negative_marking_rules or []),
            "status": version.status,
            "is_current": bool(version.is_current),
            "approved_by": str(version.approved_by),
            "approved_at": version.approved_at.isoformat() if version.approved_at else None,
            "published_at": version.published_at.isoformat() if version.published_at else None,
        }


__all__ = ["NotificationExtractionService"]
