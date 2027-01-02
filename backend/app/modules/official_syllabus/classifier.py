"""Groq-based structured classification of official APPSC notification text."""

from __future__ import annotations

import json
from typing import Any, Protocol

from groq import Groq
from pydantic import ValidationError as PydanticValidationError

from app.config.settings import Settings
from app.modules.official_syllabus.schemas import ExtractedSyllabus

SYSTEM_PROMPT = """You are an official competitive-examination curriculum archivist.
Your ONLY task is to transcribe the examination syllabus contained in the supplied
APPSC notification pages into strict JSON.

ABSOLUTE RULES:
1. NEVER invent, infer, summarize, reword, expand, or add any syllabus topic.
2. NEVER omit, drop, or merge any syllabus clause or subtopic.
3. Copy `official_wording` and `source_excerpt` VERBATIM from the cited page(s),
   preserving official terminology. Do not normalize punctuation or paraphrase.
4. Every node MUST include `source_pages` (1-based page numbers) and `source_excerpt`
   taken verbatim from those pages.
5. Maintain the exact hierarchy: stages -> papers -> subjects -> units -> topics -> subtopics.
   Keep Preliminary and Main examination stages separate when both are stated in the notification.
6. Extract metadata: notification_number, notification_date (YYYY-MM-DD), examination_name,
   issuing_authority, exam_year, metadata_source_pages.
7. For papers, extract marks, duration_minutes, and negative_marking exactly as stated.
8. If supplied page text is incomplete, truncated, or ambiguous, set `is_ambiguous: true`
   with an `ambiguity_note` and add an entry to `ambiguity_flags`. Never guess missing text.
9. Return ONLY a JSON object matching the provided schema. No markdown or commentary.

JSON schema:
{
  "notification_number": string|null,
  "notification_date": "YYYY-MM-DD"|null,
  "examination_name": string|null,
  "issuing_authority": string,
  "exam_year": integer|null,
  "metadata_source_pages": [integer],
  "stages": [{
    "code": string, "title": string, "official_wording": string,
    "source_pages": [integer], "source_excerpt": string, "display_order": integer,
    "is_ambiguous": boolean, "ambiguity_note": string|null,
    "papers": [{
      "code": string, "title": string, "official_wording": string,
      "source_pages": [integer], "source_excerpt": string, "display_order": integer,
      "marks": number|null, "duration_minutes": integer|null, "negative_marking": string|null,
      "is_ambiguous": boolean, "ambiguity_note": string|null,
      "subjects": [{
        "code": string, "title": string, "official_wording": string,
        "source_pages": [integer], "source_excerpt": string, "display_order": integer,
        "is_ambiguous": boolean, "ambiguity_note": string|null,
        "units": [{
          "code": string, "title": string, "official_wording": string,
          "source_pages": [integer], "source_excerpt": string, "display_order": integer,
          "is_ambiguous": boolean, "ambiguity_note": string|null,
          "topics": [{
            "code": string, "title": string, "official_wording": string,
            "source_pages": [integer], "source_excerpt": string, "display_order": integer,
            "is_ambiguous": boolean, "ambiguity_note": string|null,
            "subtopics": [{
              "code": string, "title": string, "official_wording": string,
              "source_pages": [integer], "source_excerpt": string, "display_order": integer,
              "is_ambiguous": boolean, "ambiguity_note": string|null
            }]
          }]
        }]
      }]
    }]
  }],
  "ambiguity_flags": [{
    "page_numbers": [integer], "description": string,
    "severity": "info"|"warning"|"critical"
  }]
}"""


class ClassificationError(Exception):
    """Raised when the classifier cannot produce a schema-valid extraction."""


class SyllabusClassifier(Protocol):
    model_name: str

    def classify(self, pages: list[dict[str, Any]]) -> ExtractedSyllabus: ...


def render_page_prompt(pages: list[dict[str, Any]]) -> str:
    readable = [p for p in pages if p.get("is_readable", True)]
    blocks = []
    for page in readable:
        header = f"=== PAGE {page['page_number']} ({page.get('extraction_method', 'text')}) ==="
        blocks.append(f"{header}\n{page.get('raw_text', '')}")
    return "\n\n".join(blocks)


class GroqSyllabusClassifier:
    def __init__(self, settings: Settings, client: Any = None) -> None:
        if not settings.groq_api_key:
            raise ClassificationError("GROQ_API_KEY is not configured")
        self.model_name = settings.groq_syllabus_model
        self._client = client or Groq(api_key=settings.groq_api_key)

    def classify(self, pages: list[dict[str, Any]]) -> ExtractedSyllabus:
        document = render_page_prompt(pages)
        if not document.strip():
            raise ClassificationError("No readable page text is available for classification")
        try:
            completion = self._client.chat.completions.create(
                model=self.model_name,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": (
                            "Official APPSC notification text with 1-based page numbers:\n\n"
                            f"{document}\n\nReturn the structured JSON extraction."
                        ),
                    },
                ],
            )
            raw = completion.choices[0].message.content
            if not raw:
                raise ClassificationError("Classifier returned an empty response")
            payload = json.loads(raw)
            return ExtractedSyllabus.model_validate(payload)
        except (PydanticValidationError, ValueError, KeyError, IndexError, AttributeError) as exc:
            raise ClassificationError(f"Classifier output failed schema validation: {exc}") from exc
        except Exception as exc:
            raise ClassificationError(f"Groq classification failed: {exc}") from exc


def get_classifier(settings: Settings) -> SyllabusClassifier | None:
    if not settings.groq_api_key:
        return None
    return GroqSyllabusClassifier(settings)
