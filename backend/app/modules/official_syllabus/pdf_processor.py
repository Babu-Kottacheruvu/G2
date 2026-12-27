"""PyMuPDF text extraction with OCR fallback for scanned official notification pages."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

import pymupdf as fitz
from PIL import Image
from pytesseract import TesseractNotFoundError, image_to_string

from app.common.errors import ValidationError
from app.config.settings import Settings

MIN_TEXT_CHARS_PER_PAGE = 40
MIN_OCR_CHARS = 20


@dataclass(frozen=True)
class PageExtraction:
    page_number: int
    raw_text: str
    normalized_text: str
    extraction_method: str
    is_readable: bool
    char_count: int
    warnings: list[str] = field(default_factory=list)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_for_match(text: str) -> str:
    """Whitespace/unicode normalization used only for verbatim clause matching."""
    value = unicodedata.normalize("NFC", text)
    value = value.replace("\u00ad", "").replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"(\w)-\n(\w)", r"\1\2", value)
    return re.sub(r"\s+", " ", value).strip()


def validate_pdf_upload(filename: str, data: bytes, settings: Settings) -> None:
    """Validate PDF extension, magic header, size, and page budget before storage."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise ValidationError(
            "Only PDF files are accepted", code="invalid_file_type", details={"filename": filename}
        )
    if not data.startswith(b"%PDF-"):
        raise ValidationError(
            "Uploaded file is not a valid PDF", code="invalid_pdf", details={"filename": filename}
        )
    if len(data) == 0 or len(data) > settings.max_upload_bytes:
        raise ValidationError(
            f"PDF size must be between 1 byte and {settings.max_upload_bytes} bytes",
            code="file_too_large",
            details={"size_bytes": len(data), "max_bytes": settings.max_upload_bytes},
        )
    try:
        with fitz.open(stream=data, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
            if doc.page_count < 1:
                raise ValidationError("PDF has no pages", code="empty_pdf")
            if doc.page_count > settings.max_pdf_pages:
                raise ValidationError(
                    f"PDF exceeds maximum of {settings.max_pdf_pages} pages",
                    code="too_many_pages",
                    details={"pages": doc.page_count, "max_pages": settings.max_pdf_pages},
                )
    except fitz.FileDataError as exc:
        raise ValidationError("PDF cannot be opened", code="corrupt_pdf") from exc


def _ocr_page(page: fitz.Page, settings: Settings) -> tuple[str, list[str]]:
    warnings: list[str] = []
    if settings.tesseract_cmd:
        from pytesseract import pytesseract

        pytesseract.tesseract_cmd = settings.tesseract_cmd
    try:
        pixmap = page.get_pixmap(dpi=settings.ocr_dpi, colorspace=fitz.csGRAY)
        image = Image.frombytes(
            "L", (pixmap.width, pixmap.height), pixmap.samples  # type: ignore[arg-type]
        )
        text = image_to_string(image, lang="eng")
    except (TesseractNotFoundError, OSError, RuntimeError, ValueError) as exc:
        return "", [f"OCR unavailable ({type(exc).__name__}); page marked unreadable"]
    clean = text.strip()
    if len(clean) < MIN_OCR_CHARS:
        warnings.append("OCR produced very little text; verify this page manually")
    return text, warnings


def extract_pages(data: bytes, settings: Settings) -> list[PageExtraction]:
    """Extract text per page; fall back to OCR on scanned or near-empty pages."""
    results: list[PageExtraction] = []
    with fitz.open(stream=data, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
        for index in range(doc.page_count):
            page = doc.load_page(index)
            raw = page.get_text("text") or ""
            has_embedded_text = bool(raw.strip())
            warnings: list[str] = []
            method = "text"
            if len(raw.strip()) < MIN_TEXT_CHARS_PER_PAGE:
                warnings.append("Low embedded text detected; OCR fallback attempted")
                ocr_text, ocr_warnings = _ocr_page(page, settings)
                warnings.extend(ocr_warnings)
                if ocr_text.strip():
                    raw = ocr_text
                    method = "hybrid" if has_embedded_text else "ocr"
                else:
                    method = "unreadable"
            normalized = normalize_for_match(raw)
            readable = method != "unreadable" and bool(normalized)
            if not readable and not any("unreadable" in w for w in warnings):
                warnings.append("Page is unreadable; manual transcription required")
            results.append(
                PageExtraction(
                    page_number=index + 1,
                    raw_text=raw,
                    normalized_text=normalized,
                    extraction_method=method,
                    is_readable=readable,
                    char_count=len(raw.strip()),
                    warnings=warnings,
                )
            )
    return results
