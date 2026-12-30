"""Validated student revision request payloads."""

from pydantic import BaseModel, ConfigDict


class RevisionCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_attempt_id: str | None = None

