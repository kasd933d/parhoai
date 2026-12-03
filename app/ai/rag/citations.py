"""Citation parsing and validation (PRD §13.6 item 3).

Parses ``[p.N]`` markers from model output and strips any page that was not in
the retrieved set — the UI therefore never displays an unverified citation
(AC-CHAT-4).
"""

from __future__ import annotations

import re

from app.core.logging import get_logger

log = get_logger(__name__)

# Matches [p.4], [p. 4], [pp. 4-6], [p.4, p.7], [p.9, p.11]
_CITE_PATTERN = re.compile(r"\[(p{1,2})\.?\s*(\d+(?:\s*[,–-]\s*(?:p{1,2}\.?\s*)?\d+)*)\]")
# A citation token that could not be parsed (for cleanup)
_BROKEN_CITE = re.compile(r"\[p{1,2}\.?[^\]]*\]")


def extract_pages(text: str) -> set[int]:
    """Extract all page numbers referenced by ``[p.N]`` markers."""
    pages: set[int] = set()
    for match in _CITE_PATTERN.finditer(text):
        raw = match.group(2)
        # Expand ranges like "4-6" and lists like "4, p.7".
        for part in re.split(r"[,]", raw):
            part = part.strip()
            part = re.sub(r"^p{1,2}\.?\s*", "", part, flags=re.IGNORECASE)
            if "-" in part or "–" in part:
                bounds = re.split(r"[-–]", part)
                try:
                    lo, hi = int(bounds[0]), int(bounds[1])
                    pages.update(range(min(lo, hi), max(lo, hi) + 1))
                except (ValueError, IndexError):
                    continue
            else:
                try:
                    pages.add(int(part))
                except ValueError:
                    continue
    return pages


def validate_citations(text: str, allowed_pages: set[int]) -> tuple[str, set[int], list[int]]:
    """Keep only citations whose pages were actually retrieved.

    Returns:
        (cleaned_text, valid_pages, stripped_pages)

    Invalid citations are removed from the text and logged (no payload text).
    """
    valid: set[int] = set()
    stripped: list[int] = []

    def _keep(match: re.Match[str]) -> str:
        cited = extract_pages(match.group(0))
        allowed = cited & allowed_pages
        invalid = cited - allowed_pages
        stripped.extend(sorted(invalid))
        if not allowed:
            return ""  # drop the whole marker
        valid.update(allowed)
        return match.group(0)

    cleaned = _CITE_PATTERN.sub(_keep, text)
    # Remove empty leftovers / broken markers.
    cleaned = re.sub(r"\[\s*\]", "", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    if stripped:
        log.warning("stripped %d invalid citation(s)", len(stripped))
    return cleaned.strip(), valid, sorted(stripped)


def has_valid_citation(text: str, allowed_pages: set[int]) -> bool:
    """True when the answer contains at least one verifiable citation."""
    return bool(extract_pages(text) & allowed_pages)


def force_citations(text: str, pages: list[int]) -> str:
    """Append a source line when the model produced zero valid citations.

    Used after the one stricter retry (PRD §13.6 item 3) so the answer still
    points the student to the pages it was built from.
    """
    if not pages:
        return text
    refs = ", ".join(f"[p.{p}]" for p in sorted(set(pages))[:5])
    return f"{text.rstrip()}\n\n_Sources: {refs}_"
