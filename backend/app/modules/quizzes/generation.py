"""Groq question generation grounded in administrator-approved source material."""

from __future__ import annotations

import json
import time
from typing import Any, Protocol

from groq import Groq
from pydantic import ValidationError as PydanticValidationError

from app.common.errors import ExternalServiceError
from app.config.settings import Settings
from app.modules.quizzes.schemas import QuestionGenerationOutput, QuestionGenerationRequest


class CompletionClient(Protocol):
    chat: Any


class GroqQuestionGenerator:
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
        self.timeout_seconds = settings.lesson_generation_timeout_seconds
        self.max_attempts = settings.lesson_generation_max_attempts
        self.retry_base_seconds = settings.lesson_generation_retry_base_seconds
        self._client = client or Groq(
            api_key=settings.groq_api_key,
            timeout=self.timeout_seconds,
            max_retries=0,
        )
        self._sleep = sleep

    def generate(
        self,
        request: QuestionGenerationRequest,
        *,
        topic: dict[str, str],
        references: list[dict[str, Any]],
    ) -> QuestionGenerationOutput:
        schema = QuestionGenerationOutput.model_json_schema()
        system_prompt = (
            "You author one APPSC Group 2 objective assessment question for administrator "
            "review. Use only facts supported by the supplied approved reference excerpts. "
            "Do not invent facts, sources, or previous examination questions. Return one "
            "JSON object matching the supplied schema. The question must have exactly four "
            "options A-D, exactly one correct option, full English and natural Telugu "
            "wording, a detailed explanation in each language, and an explanation for every "
            "option in each language. Never create a multiple-select question."
        )
        source_text = json.dumps(references, ensure_ascii=False)
        user_prompt = json.dumps(
            {
                "schema": schema,
                "requested_question": {
                    "question_type": request.question_type,
                    "difficulty": request.difficulty,
                    "syllabus": topic,
                },
                "approved_sources": source_text,
            },
            ensure_ascii=False,
        )
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                completion = self._client.chat.completions.create(
                    model=self.model_name,
                    temperature=0.2,
                    max_tokens=7000,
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
                        "Groq returned an empty question response",
                        code="empty_question_response",
                    )
                try:
                    return QuestionGenerationOutput.model_validate(json.loads(raw))
                except (json.JSONDecodeError, PydanticValidationError) as exc:
                    raise ExternalServiceError(
                        "Groq question response did not match the required schema",
                        code="invalid_question_response",
                        details=(
                            {"errors": exc.errors(include_url=False)}
                            if isinstance(exc, PydanticValidationError)
                            else None
                        ),
                    ) from exc
            except ExternalServiceError:
                raise
            except Exception as exc:
                last_error = exc
                status_code = getattr(exc, "status_code", None)
                retryable = status_code == 429 or (
                    isinstance(status_code, int) and status_code >= 500
                )
                if not retryable or attempt == self.max_attempts:
                    break
                self._sleep(self.retry_base_seconds * (2 ** (attempt - 1)))

        raise ExternalServiceError(
            "Groq question generation failed after the configured retry policy",
            code="question_generation_failed",
            details={"model": self.model_name, "attempts": self.max_attempts},
        ) from last_error


__all__ = ["GroqQuestionGenerator"]
