"""Text cleaning before chunking (PRD §13.3).

- Normalise whitespace, keep paragraph breaks
- De-hyphenate line-break hyphens (``-\\n``)
- Drop repeated headers/footers (lines appearing on > 50% of pages)
"""

from __future__ import annotations

import re
from collections import Counter

from app.pdf.extractor import ExtractedPage

# Matches a hyphen directly before a newline (word split across lines).
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
# Trailing/leading whitespace on each line.
_LINE_WS = re.compile(r"[ \t]+")


def dehyphenate(text: str) -> str:
    """Join words split by a line-break hyphen: ``inter-\nnational`` → ``international``."""
    return _HYPHEN_BREAK.sub(r"\1\2", text)


def normalize_whitespace(text: str) -> str:
    """Trim lines, join visual line-wraps into spaces, keep paragraph breaks.

    A single newline inside a paragraph is a PDF line wrap (not real content),
    so it becomes a space; blank lines remain paragraph separators.
    """
    lines = [_LINE_WS.sub(" ", line).strip() for line in text.split("\n")]
    paragraphs: list[str] = []
    current: list[str] = []
    for line in lines:
        if line:
            current.append(line)
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs).strip()


def detect_boilerplate(pages: list[ExtractedPage], min_pages: int = 4) -> set[str]:
    """Return lines that appear as headers/footers on >50% of pages (§13.3).

    Requires at least ``min_pages`` pages to avoid false positives on short PDFs.
    """
    if len(pages) < min_pages:
        return set()
    threshold = len(pages) * 0.5
    counts: Counter[str] = Counter()
    for page in pages:
        # Consider only the first and last 3 lines of each page.
        lines = [ln.strip() for ln in page.text.splitlines() if ln.strip()]
        edge_lines = lines[:3] + lines[-3:]
        for line in set(edge_lines):
            if len(line) > 3:  # ignore tiny fragments
                counts[line] += 1
    return {line for line, n in counts.items() if n > threshold}


def clean_page(text: str, boilerplate: set[str]) -> str:
    """Clean one page's text: remove boilerplate lines, de-hyphenate, normalise."""
    if boilerplate:
        kept = [ln for ln in text.splitlines() if ln.strip() not in boilerplate]
        text = "\n".join(kept)
    text = dehyphenate(text)
    return normalize_whitespace(text)


def clean_pages(pages: list[ExtractedPage]) -> list[ExtractedPage]:
    """Clean every page while preserving page numbers (FR-DOC-3)."""
    boilerplate = detect_boilerplate(pages)
    return [
        ExtractedPage(page_number=p.page_number, text=clean_page(p.text, boilerplate))
        for p in pages
    ]
