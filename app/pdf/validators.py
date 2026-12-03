"""PDF validation checks (PRD §8.2, §10.2, §17).

Order of checks mirrors the upload flowchart in PRD §10.2:
extension → magic bytes → size → hash → pages → text thresholds.
"""

from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings
from app.core.errors import (
    EmptyPdfError,
    FileTooLargeError,
    ScannedPdfError,
    TooManyPagesError,
    UnsupportedFileError,
)

#: Magic byte every real PDF starts with (FR-DOC-1).
PDF_MAGIC = b"%PDF-"


def validate_extension(filename: str) -> None:
    """Only ``.pdf`` files are accepted (FR-DOC-1)."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise UnsupportedFileError()


def validate_magic_bytes(data: bytes) -> None:
    """Reject renamed non-PDF files (e.g. .exe renamed to .pdf — §18.4.2)."""
    if not data.startswith(PDF_MAGIC):
        raise UnsupportedFileError()


def validate_size(size_bytes: int) -> None:
    """Size cap before reading the file fully (SEC-3, FR-DOC-2)."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    if size_bytes > limit:
        raise FileTooLargeError(
            f"This file is larger than {get_settings().max_upload_mb} MB. "
            "Please upload a smaller PDF or split it."
        )


def validate_page_count(page_count: int) -> None:
    """Page cap (FR-DOC-2)."""
    settings = get_settings()
    if page_count > settings.max_pages:
        raise TooManyPagesError(
            f"This PDF has {page_count} pages; the limit is {settings.max_pages}. "
            "Please upload a shorter part."
        )


def validate_text_presence(pages_text: list[str], *, image_page_count: int = 0) -> None:
    """Reject empty and scanned/image-only PDFs (PRD §10.2 thresholds, §17).

    Decision order:
    - No selectable text at all → image-only pages mean *scanned*, otherwise *empty*.
    - Some text but total < MIN_TOTAL_CHARS → text spread over <30% of pages means
      *scanned* (image-only pages with stray text), otherwise *empty*.
    - Total OK but <30% of pages have >= MIN_PAGE_CHARS → *scanned* (§10.2).
    """
    settings = get_settings()
    total_chars = sum(len(t) for t in pages_text)
    has_any_text = any(t.strip() for t in pages_text)

    if not pages_text or total_chars < settings.min_total_chars:
        if not has_any_text:
            if image_page_count > 0:
                raise ScannedPdfError()
            raise EmptyPdfError()
        # Some text, but far too little: a handful of stray characters across
        # many pages is the classic scan; a little text on few pages is empty.
        ratio_any = sum(1 for t in pages_text if t.strip()) / len(pages_text)
        if ratio_any < settings.min_text_page_ratio:
            raise ScannedPdfError()
        raise EmptyPdfError()

    pages_with_text = sum(
        1 for t in pages_text if len(t) >= settings.min_page_chars
    )
    ratio = pages_with_text / len(pages_text)
    if ratio < settings.min_text_page_ratio:
        raise ScannedPdfError()


def validate_upload(filename: str, data: bytes, size_bytes: int | None = None) -> None:
    """Run all pre-parse checks (extension, magic bytes, size)."""
    validate_extension(filename)
    validate_magic_bytes(data)
    validate_size(size_bytes if size_bytes is not None else len(data))


def is_pdf_file(path: Path) -> bool:
    """True when the file exists and starts with the PDF magic bytes."""
    try:
        with path.open("rb") as fh:
            return fh.read(len(PDF_MAGIC)) == PDF_MAGIC
    except OSError:
        return False
