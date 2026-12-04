"""PDF extraction & validation tests (M2, PRD §18.2, AC-DOC-1/2)."""

from __future__ import annotations

import pytest

from app.core.errors import (
    CorruptPdfError,
    EmptyPdfError,
    EncryptedPdfError,
    FileTooLargeError,
    ScannedPdfError,
    TooManyPagesError,
    UnsupportedFileError,
)
from app.pdf.cleaner import clean_pages, dehyphenate, detect_boilerplate, normalize_whitespace
from app.pdf.extractor import ExtractedPage, extract_pages
from app.pdf.validators import (
    validate_magic_bytes,
    validate_page_count,
    validate_size,
    validate_text_presence,
    validate_upload,
)
from tests.fixtures import pdf_factory


# --------------------------------------------------------------------------- #
# Extraction (FR-DOC-3): page numbers preserved
# --------------------------------------------------------------------------- #
def test_extract_text_pdf_page_numbers() -> None:
    extracted = extract_pages(pdf_factory.multi_page_pdf(5))
    assert extracted.page_count == 5
    assert [p.page_number for p in extracted.pages] == [1, 2, 3, 4, 5]
    assert "Page 3 heading" in extracted.pages[2].text
    assert extracted.total_chars > 0


def test_extract_single_page() -> None:
    extracted = extract_pages(pdf_factory.one_page_pdf())
    assert extracted.page_count == 1
    assert "Hello ParhoAI" in extracted.pages[0].text


def test_extract_rejects_encrypted() -> None:
    with pytest.raises(EncryptedPdfError):
        extract_pages(pdf_factory.encrypted_pdf())


def test_extract_rejects_corrupt() -> None:
    with pytest.raises(CorruptPdfError):
        extract_pages(pdf_factory.corrupt_pdf())


def test_extract_timeout_guard_exists() -> None:
    """SEC-4: extraction runs with a hard timeout (attribute check)."""
    from app.pdf.extractor import EXTRACT_TIMEOUT_SECONDS

    assert EXTRACT_TIMEOUT_SECONDS <= 60


# --------------------------------------------------------------------------- #
# Validation (FR-DOC-1/2, §17 messages)
# --------------------------------------------------------------------------- #
def test_reject_non_pdf_extension() -> None:
    with pytest.raises(UnsupportedFileError):
        validate_upload("notes.txt", b"hello")


def test_reject_renamed_executable() -> None:
    """§18.4.2: .exe renamed to .pdf fails the magic-bytes check."""
    with pytest.raises(UnsupportedFileError):
        validate_upload("malware.pdf", pdf_factory.not_a_pdf())


def test_magic_bytes_accept_real_pdf() -> None:
    validate_magic_bytes(pdf_factory.one_page_pdf())  # should not raise


def test_reject_oversize() -> None:
    with pytest.raises(FileTooLargeError) as exc:
        validate_size(11 * 1024 * 1024)  # default limit 10 MB
    assert "10 MB" in exc.value.user_message


def test_oversize_boundary() -> None:
    """§18.5: exactly 10 MB is accepted; one byte more is rejected."""
    validate_size(10 * 1024 * 1024)
    with pytest.raises(FileTooLargeError):
        validate_size(10 * 1024 * 1024 + 1)


def test_page_count_limit() -> None:
    validate_page_count(150)  # at the limit: OK
    with pytest.raises(TooManyPagesError) as exc:
        validate_page_count(151)
    assert "151 pages" in exc.value.user_message
    assert "150" in exc.value.user_message


def test_empty_text_rejected() -> None:
    with pytest.raises(EmptyPdfError):
        validate_text_presence(["", "", ""])


def test_scanned_pdf_rejected() -> None:
    """§10.2: <30% of pages have ≥50 chars → scanned (image-only) message."""
    pages = [""] * 9 + ["x" * 30]  # 1/10 pages with meaningful text
    with pytest.raises(ScannedPdfError) as exc:
        validate_text_presence(pages)
    assert "scanned" in exc.value.user_message.lower()


def test_good_text_accepted() -> None:
    pages = ["This page has plenty of readable text. " * 5] * 3
    validate_text_presence(pages)  # should not raise


def test_too_few_total_chars_rejected() -> None:
    with pytest.raises(EmptyPdfError):
        validate_text_presence(["tiny"])


# --------------------------------------------------------------------------- #
# Cleaner (§13.3)
# --------------------------------------------------------------------------- #
def test_dehyphenation() -> None:
    assert dehyphenate("inter-\nnational") == "international"
    assert dehyphenate("well known") == "well known"


def test_normalize_whitespace_keeps_paragraphs() -> None:
    text = "Line one.   \nLine two.\n\n\n\nParagraph two."
    out = normalize_whitespace(text)
    assert "Line one. Line two." in out
    assert "\n\n\n" not in out


def test_boilerplate_header_removed() -> None:
    """A header line appearing on >50% of pages is dropped (§13.3)."""
    pages = [
        ExtractedPage(1, "UNIVERSITY OF TEST\nNotes about topic one."),
        ExtractedPage(2, "UNIVERSITY OF TEST\nNotes about topic two."),
        ExtractedPage(3, "UNIVERSITY OF TEST\nNotes about topic three."),
        ExtractedPage(4, "UNIVERSITY OF TEST\nNotes about topic four."),
    ]
    boilerplate = detect_boilerplate(pages)
    assert "UNIVERSITY OF TEST" in boilerplate
    cleaned = clean_pages(pages)
    assert all("UNIVERSITY OF TEST" not in p.text for p in cleaned)
    assert "topic two" in cleaned[1].text


def test_clean_pages_preserves_page_numbers() -> None:
    pages = [ExtractedPage(1, "alpha"), ExtractedPage(2, "beta")]
    cleaned = clean_pages(pages)
    assert [p.page_number for p in cleaned] == [1, 2]
