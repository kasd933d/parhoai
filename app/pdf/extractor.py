"""PDF text extraction with page numbers preserved (PRD FR-DOC-3, §8.2).

Uses ``pypdf`` (licence simplicity — PRD §12.1). Extraction runs inside a
60-second thread guard (SEC-4) so a malicious PDF cannot hang the app.
"""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass

from app.core.errors import CorruptPdfError, EncryptedPdfError
from app.core.logging import get_logger

log = get_logger(__name__)

#: Hard limit for parsing one PDF (SEC-4).
EXTRACT_TIMEOUT_SECONDS = 60


@dataclass
class ExtractedPage:
    """Text of one page with its 1-based page number."""

    page_number: int
    text: str


@dataclass
class ExtractedPdf:
    """Full extraction result for a document."""

    pages: list[ExtractedPage]
    #: Pages that contain an image XObject (scanned-PDF detection, §17).
    image_page_count: int = 0

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def total_chars(self) -> int:
        return sum(len(p.text) for p in self.pages)


def _has_image(page: object) -> bool:
    """True when the page resources include an image XObject (never raises)."""
    try:
        resources = page.get("/Resources")  # type: ignore[attr-defined]
        if resources is None:
            return False
        xobjects = resources.get("/XObject")
        if xobjects is None:
            return False
        for obj in xobjects.get_object().values():  # type: ignore[union-attr]
            if obj.get_object().get("/Subtype") == "/Image":
                return True
    except Exception:  # noqa: BLE001 - malformed resources just mean "no image"
        return False
    return False


def _extract(data: bytes) -> ExtractedPdf:
    """Perform the actual pypdf parse (runs in a worker thread)."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # pypdf raises many error types for corrupt files
        log.warning("pdf parse failed: %s", type(exc).__name__)
        raise CorruptPdfError() from exc

    if reader.is_encrypted:
        # Try the common empty password; if that fails it is truly locked.
        try:
            if not reader.decrypt(""):
                raise EncryptedPdfError()
        except EncryptedPdfError:
            raise
        except Exception as exc:  # noqa: BLE001 - any decrypt failure = protected
            raise EncryptedPdfError() from exc

    pages: list[ExtractedPage] = []
    image_pages = 0
    try:
        for index, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(ExtractedPage(page_number=index, text=text))
            if _has_image(page):
                image_pages += 1
    except Exception as exc:  # noqa: BLE001 - damaged page internals
        log.warning("pdf page extraction failed: %s", type(exc).__name__)
        raise CorruptPdfError() from exc

    if not pages:
        raise CorruptPdfError()
    return ExtractedPdf(pages=pages, image_page_count=image_pages)


def extract_pages(data: bytes) -> ExtractedPdf:
    """Extract per-page text with a timeout guard (FR-DOC-3, SEC-4).

    Raises:
        EncryptedPdfError: password-protected PDF.
        CorruptPdfError: unreadable/damaged PDF.
    """
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_extract, data)
        try:
            return future.result(timeout=EXTRACT_TIMEOUT_SECONDS)
        except FuturesTimeout as exc:
            log.warning("pdf extraction timed out")
            raise CorruptPdfError(
                "We couldn't read this PDF (it took too long to process). "
                "Try re-saving it as a PDF."
            ) from exc
