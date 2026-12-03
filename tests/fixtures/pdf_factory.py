"""Fixture PDF builders (PRD §19, §18.2 extraction tests).

Generates minimal but *real* PDF files as bytes so tests cover pypdf parsing
end-to-end: text PDFs, multi-page, empty, image-only (scanned), encrypted,
corrupt and non-PDF-renamed files. No external files needed — everything is
constructed in memory, then optionally written to tests/fixtures/ for manual QA.
"""

from __future__ import annotations

import io


def _build_pdf(pages: list[str], *, image_only: bool = False) -> bytes:
    """Build a valid PDF with one content stream per page.

    Args:
        pages: text lines to place on each page (ignored if image_only).
        image_only: emit a tiny image instead of text (simulates a scan).
    """
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)  # 1-based object number

    # Reserve object numbers: 1=catalog, 2=pages, then per-page pairs, font/img.
    catalog_num = add(b"")  # placeholder, filled after pages obj is known
    pages_num = add(b"")

    page_nums: list[int] = []
    content_nums: list[int] = []
    for text in pages:
        if image_only:
            # Minimal 1x1 grayscale image drawn over the whole page.
            stream = b"q 612 0 0 792 0 0 cm /Im0 Do Q"
        else:
            lines = text.split("\n")
            ops = ["BT /F1 12 Tf 50 740 Td 14 TL"]
            for line in lines:
                safe = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
                ops.append(f"({safe}) Tj T*")
            ops.append("ET")
            stream = "\n".join(ops).encode("latin-1", errors="replace")
        content = add(
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
        content_nums.append(content)
        page_num = add(b"")  # placeholder for page objects
        page_nums.append(page_num)

    if image_only:
        # 8x8 grayscale image data.
        img_data = bytes([128] * 64)
        img_num = add(
            b"<< /Type /XObject /Subtype /Image /Width 8 /Height 8 "
            b"/ColorSpace /DeviceGray /BitsPerComponent 8 /Length 64 >>\n"
            b"stream\n" + img_data + b"\nendstream"
        )
    else:
        font_num = add(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
        )

    # Fill in page objects now that content numbers are known.
    for i, page_num in enumerate(page_nums):
        if image_only:
            resources = f"<< /XObject << /Im0 {img_num} 0 R >> >>".encode()
        else:
            resources = f"<< /Font << /F1 {font_num} 0 R >> >>".encode()
        objects[page_num - 1] = (
            f"<< /Type /Page /Parent {pages_num} 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_nums[i]} 0 R /Resources {resources.decode()} >>".encode()
        )

    kids = " ".join(f"{n} 0 R" for n in page_nums)
    objects[pages_num - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_nums)} >>".encode()
    )
    objects[catalog_num - 1] = f"<< /Type /Catalog /Pages {pages_num} 0 R >>".encode()

    # Assemble with a correct xref table.
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0] * (len(objects) + 1)
    for num, body in enumerate(objects, start=1):
        offsets[num] = out.tell()
        out.write(f"{num} 0 obj\n".encode())
        out.write(body)
        out.write(b"\nendobj\n")
    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for num in range(1, len(objects) + 1):
        out.write(f"{offsets[num]:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_num} 0 R >>\n".encode()
    )
    out.write(f"startxref\n{xref_pos}\n%%EOF\n".encode())
    return out.getvalue()


# --------------------------------------------------------------------------- #
# Named fixtures (PRD §18.2)
# --------------------------------------------------------------------------- #
def text_pdf(pages: list[str] | None = None) -> bytes:
    """A normal text PDF (default: 3 pages of study notes)."""
    if pages is None:
        pages = [
            "Chapter 1: Photosynthesis\nPhotosynthesis is the process plants use "
            "to make food from sunlight, water and carbon dioxide.",
            "Chapter 2: Respiration\nCellular respiration releases energy from "
            "glucose. It happens in the mitochondria.",
            "Chapter 3: Ecology\nAn ecosystem includes living organisms and "
            "their environment. Food chains show energy flow.",
        ]
    return _build_pdf(pages)


def one_page_pdf(text: str = "Hello ParhoAI. This is a single page document for testing.") -> bytes:
    """Single-page text PDF."""
    return _build_pdf([text])


def multi_page_pdf(page_count: int = 12, words_per_page: int = 60) -> bytes:
    """N-page text PDF used for page-count and chunking tests."""
    pages = []
    for i in range(1, page_count + 1):
        body = " ".join(f"topic{i} word{j} sentence{j} about subject{j % 7}."
                        for j in range(words_per_page))
        pages.append(f"Page {i} heading\n{body}")
    return _build_pdf(pages)


def empty_pdf() -> bytes:
    """Valid PDF with a page that has no text at all (→ empty/scanned)."""
    return _build_pdf([""])


def scanned_pdf(page_count: int = 5) -> bytes:
    """Image-only PDF: no extractable text on any page (→ scanned rejection)."""
    return _build_pdf([""] * page_count, image_only=True)


def encrypted_pdf(password: str = "secret") -> bytes:
    """Password-protected PDF (pypdf writes the encryption)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    # Re-open and encrypt with pypdf to guarantee a real encrypted file.
    reader_writer = PdfWriter(clone_from=io.BytesIO(buf.getvalue()))
    reader_writer.encrypt(password)
    out = io.BytesIO()
    reader_writer.write(out)
    return out.getvalue()


def corrupt_pdf() -> bytes:
    """Starts with %PDF- but is truncated/garbage (→ corrupt rejection)."""
    return b"%PDF-1.4\n" + b"\x00\x01garbage-not-a-real-pdf" * 10


def not_a_pdf() -> bytes:
    """An executable renamed to .pdf (→ magic-bytes rejection, §18.4.2)."""
    return b"MZ\x90\x00\x03fake-executable-content" * 5
