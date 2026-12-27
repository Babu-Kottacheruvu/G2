"""Private storage abstraction for official APPSC notification PDFs.

Production uses a private Supabase Storage bucket with the server-only service-role key.
Local development uses a non-public filesystem directory and an authenticated admin
download endpoint; files are never served from the static/frontend directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from supabase import create_client

from app.common.errors import ExternalServiceError
from app.config.settings import Settings


class PrivateDocumentStorage(Protocol):
    def upload(self, notification_id: str, filename: str, data: bytes) -> tuple[str, str]: ...

    def download(self, bucket: str, path: str) -> bytes: ...

    def signed_url(self, bucket: str, path: str, expires_in: int = 900) -> str | None: ...


class SupabasePrivateStorage:
    def __init__(self, settings: Settings) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise ExternalServiceError("Supabase server credentials are not configured")
        self._bucket = settings.supabase_storage_bucket
        self._client = create_client(settings.supabase_url, settings.supabase_service_role_key)

    def upload(self, notification_id: str, filename: str, data: bytes) -> tuple[str, str]:
        safe_name = Path(filename).name.replace(" ", "_")
        path = f"{notification_id}/{safe_name}"
        try:
            self._client.storage.from_(self._bucket).upload(
                path,
                data,
                {"content-type": "application/pdf", "upsert": False},
            )
        except Exception as exc:
            raise ExternalServiceError(f"Failed to store original PDF: {exc}") from exc
        return self._bucket, path

    def download(self, bucket: str, path: str) -> bytes:
        try:
            return bytes(self._client.storage.from_(bucket).download(path))
        except Exception as exc:
            raise ExternalServiceError(f"Failed to read original PDF: {exc}") from exc

    def signed_url(self, bucket: str, path: str, expires_in: int = 900) -> str | None:
        try:
            result = self._client.storage.from_(bucket).create_signed_url(path, expires_in)
            return str(result.get("signedURL") or result.get("signed_url"))
        except Exception:
            return None


class LocalPrivateStorage:
    """Development-only private storage (never exposed via static routes)."""

    def __init__(self, settings: Settings) -> None:
        self._root = Path(settings.private_docs_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def upload(self, notification_id: str, filename: str, data: bytes) -> tuple[str, str]:
        safe_name = Path(filename).name.replace(" ", "_")
        path = f"{notification_id}/{safe_name}"
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return "local-private", path

    def download(self, bucket: str, path: str) -> bytes:
        if bucket != "local-private":
            raise ExternalServiceError("Unknown storage bucket")
        return self._resolve(path).read_bytes()

    def signed_url(self, bucket: str, path: str, expires_in: int = 900) -> str | None:
        # Admin frontend uses the authenticated /document endpoint for local dev.
        return None

    def _resolve(self, path: str) -> Path:
        target = (self._root / path).resolve()
        if not target.is_relative_to(self._root):
            raise ExternalServiceError("Invalid storage path")
        return target


def get_storage(settings: Settings) -> PrivateDocumentStorage:
    if settings.supabase_url and settings.supabase_service_role_key:
        return SupabasePrivateStorage(settings)
    return LocalPrivateStorage(settings)
