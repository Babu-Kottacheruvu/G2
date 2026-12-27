"""Groq inference for one structured lesson language at a time."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Protocol

from groq import Groq
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import ExternalServiceError
from app.config.settings import Settings
from app.modules.lessons.prompts import build_lesson_prompt
from app.modules.lessons.schemas import LessonLanguageContent


class CompletionClient(Protocol):
    chat: Any


@dataclass(frozen=True)
class InferenceResult:
    content: LessonLanguageContent
    model: str
    prompt_tokens: int
    completion_tokens: int
    attempts: int


class GroqLessonGenerator:
    """Calls Groq with bounded retries and strict, language-specific JSON validation."""

    def __init__(
        self,
        settings: Settings,
        client: CompletionClient | None = None,
        *,
        sleep: Any = time.sleep,
    ) -> None:
        if not settings.groq_api_key:
            raise ExternalServiceError("GROQ_API_KEY is not configured", code="groq_not_configured")
        self.model_name = settings.groq_lesson_model
        self.max_completion_tokens = settings.groq_lesson_max_completion_tokens
        self.timeout_seconds = settings.lesson_generation_timeout_seconds
        self.max_attempts = settings.lesson_generation_max_attempts
        self.retry_base_seconds = settings.lesson_generation_retry_base_seconds
        self._client = client or Groq(
            api_key=settings.groq_api_key,
            timeout=self.timeout_seconds,
            max_retries=0,
        )
        self._sleep = sleep

    def generate_language(
        self,
        *,
        language: str,
        syllabus_version: dict[str, Any],
        subject: dict[str, Any],
        unit: dict[str, Any],
        topic: dict[str, Any],
        subtopics: list[dict[str, Any]],
        teacher: dict[str, Any],
        references: list[dict[str, Any]],
        previous_context: str | None,
        preferred_language: str = "both",
    ) -> InferenceResult:
        system_prompt, user_prompt = build_lesson_prompt(
            language=language,
            syllabus_version=syllabus_version,
            subject=subject,
            unit=unit,
            topic=topic,
            subtopics=subtopics,
            teacher=teacher,
            references=references,
            previous_context=previous_context,
            preferred_language=preferred_language,
            schema=LessonLanguageContent.model_json_schema(),
        )
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                completion = self._client.chat.completions.create(
                    model=self.model_name,
                    temperature=0.2,
                    max_tokens=self.max_completion_tokens,
                    timeout=self.timeout_seconds,
                    response_format={"type": "json_object"},
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
                raw = completion.choices[0].message.content
                if not raw:
                    raise ExternalServiceError(
                        "Groq returned an empty lesson response", code="empty_lesson_response"
                    )
                parsed = LessonLanguageContent.model_validate(json.loads(raw))
                if parsed.language != language:
                    raise ExternalServiceError(
                        "Groq returned content with the wrong language label",
                        code="lesson_language_mismatch",
                    )
                usage = completion.usage
                return InferenceResult(
                    content=parsed,
                    model=self.model_name,
                    prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
                    completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
                    attempts=attempt,
                )
            except PydanticValidationError as exc:
                raise ExternalServiceError(
                    "Groq lesson response did not match the required schema",
                    code="invalid_lesson_response",
                    details={"errors": exc.errors(include_url=False)},
                ) from exc
            except (json.JSONDecodeError, IndexError, AttributeError, TypeError) as exc:
                raise ExternalServiceError(
                    "Groq lesson response could not be parsed",
                    code="invalid_lesson_response",
                ) from exc
            except ExternalServiceError:
                raise
            except Exception as exc:
                last_error = exc
                if not _is_retryable(exc) or attempt == self.max_attempts:
                    break
                self._sleep(self.retry_base_seconds * (2 ** (attempt - 1)))

        raise ExternalServiceError(
            "Groq lesson generation failed after the configured retry policy",
            code="groq_generation_failed",
            details={
                "model": self.model_name,
                "attempts": min(attempt, self.max_attempts),
                "retryable": _is_retryable(last_error) if last_error else False,
            },
        ) from last_error


def _is_retryable(error: Exception) -> bool:
    """Retry rate limits, transient HTTP failures, and transport-level errors."""
    status_code = getattr(error, "status_code", None)
    if status_code == 429 or (isinstance(status_code, int) and status_code >= 500):
        return True
    return status_code is None and not isinstance(error, ValueError | KeyError)


__all__ = ["GroqLessonGenerator", "InferenceResult"]
