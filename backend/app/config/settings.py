"""Environment-driven application settings (Pydantic v2)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    """Validated configuration loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Group2 Academy AI"
    flask_env: Literal["development", "testing", "production"] = "development"
    flask_debug: bool = False
    secret_key: str = DEV_SECRET
    api_version: str = "v1"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Leave blank for local SQLite development; set to a PostgreSQL URL in production.
    database_url: str | None = None

    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    supabase_jwt_secret: str | None = None
    supabase_jwt_audience: str = "authenticated"
    auth_rate_limit: str = "30 per minute"

    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    groq_syllabus_model: str = "llama-3.3-70b-versatile"

    # Official APPSC notification extraction
    supabase_storage_bucket: str = "official-notifications"
    max_upload_bytes: int = 20 * 1024 * 1024
    max_pdf_pages: int = 300
    ocr_dpi: int = 200
    tesseract_cmd: str | None = None
    private_docs_dir: Path = PROJECT_ROOT / "instance" / "private_docs"

    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> Settings:
        if self.flask_env == "production" and self.secret_key == DEV_SECRET:
            raise ValueError("SECRET_KEY must be set explicitly in production")
        if self.flask_env == "production" and not self.database_url:
            raise ValueError("DATABASE_URL must be set in production")
        if self.flask_env == "production" and not (self.supabase_url or self.supabase_jwt_secret):
            raise ValueError(
                "SUPABASE_URL (JWKS) or SUPABASE_JWT_SECRET must be set in production"
            )
        if self.flask_env == "production" and not (
            self.supabase_url and self.supabase_service_role_key
        ):
            raise ValueError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for private "
                "notification storage in production"
            )
        return self

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        instance_dir = PROJECT_ROOT / "instance"
        instance_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{instance_dir / 'group2_dev.db'}"

    @property
    def is_testing(self) -> bool:
        return self.flask_env == "testing"

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings; call `get_settings.cache_clear()` in tests."""
    return Settings()
