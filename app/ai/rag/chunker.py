"""Page-aware chunker (PRD §13.3).

Key rules:
- Target ~CHUNK_SIZE characters (default 1000 ≈ 200–250 tokens)
- Overlap CHUNK_OVERLAP characters between consecutive chunks
- **Chunks never span pages** → exact page citations are always possible
- Very short pages (< 200 chars) merge with the next page's start for context
  but keep ``page_start``/``page_end`` so both pages get cited.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings

#: Pages shorter than this are merged with the next page for context (§13.3).
SHORT_PAGE_CHARS = 200
#: Sentence boundary detection: end punctuation followed by space/newline.
_SENTENCE_BREAK = ".!?۔"


@dataclass
class Chunk:
    """One indexable text chunk with its page range."""

    chunk_index: int
    page_start: int
    page_end: int
    text: str

    @property
    def char_count(self) -> int:
        return len(self.text)


def _split_paragraphs(text: str) -> list[str]:
    """Split on blank lines first (recursive split level 1)."""
    parts = [p.strip() for p in text.split("\n\n")]
    return [p for p in parts if p]


def _split_sentences(text: str) -> list[str]:
    """Split a paragraph into sentences (recursive split level 2).

    Simple, dependency-free splitter that handles ``. ! ?`` and Urdu
    full-stop ``۔``; keeps the delimiter with the preceding sentence.
    """
    sentences: list[str] = []
    current = ""
    for i, ch in enumerate(text):
        current += ch
        if ch in _SENTENCE_BREAK:
            # Include trailing closing quotes/brackets.
            j = i + 1
            while j < len(text) and text[j] in "\"')”’]":
                current += text[j]
                j += 1
            # Require whitespace or end after the punctuation.
            if j >= len(text) or text[j] in " \n\t":
                sentences.append(current.strip())
                current = ""
    if current.strip():
        sentences.append(current.strip())
    return [s for s in sentences if s]


def _pack_units(units: list[str], *, size: int, overlap: int) -> list[str]:
    """Greedy-pack units into chunks of ≤ ``size`` chars with ``overlap``.

    A single unit longer than ``size`` is hard-split (never emitted oversized).
    """
    chunks: list[str] = []
    current = ""

    def _flush() -> None:
        nonlocal current
        if current:
            chunks.append(current)
            # Start the next chunk with the tail of this one (overlap).
            current = current[-overlap:] if overlap and len(current) > overlap else ""

    for unit in units:
        candidate = f"{current} {unit}".strip() if current else unit
        if len(candidate) <= size:
            current = candidate
            continue
        # Unit doesn't fit: close current chunk first.
        _flush()
        if len(unit) <= size:
            current = unit
        else:
            # Hard-split an oversized unit on sentence/space boundaries.
            start = 0
            while start < len(unit):
                end = min(start + size, len(unit))
                if end < len(unit):
                    # Prefer breaking at the last space within the window.
                    space = unit.rfind(" ", start, end)
                    if space > start + size // 2:
                        end = space
                piece = unit[start:end].strip()
                if piece:
                    chunks.append(piece)
                start = end
            current = ""
    if current:
        chunks.append(current)
    return [c for c in chunks if c]


def _expand_with_overlap(packed: list[str], *, overlap: int) -> list[str]:
    """Re-apply overlap between already-packed chunks (packing is exact-size).

    Overlap is applied by prepending the tail of the previous chunk so that
    context near boundaries is not lost — while never exceeding size + tolerance
    unless a single sentence itself is longer than the limit.
    """
    if overlap <= 0 or len(packed) < 2:
        return packed
    result: list[str] = [packed[0]]
    for i in range(1, len(packed)):
        prev_tail = result[-1][-overlap:]
        # Avoid duplicating if the chunk already starts with that tail.
        if packed[i].startswith(prev_tail):
            result.append(packed[i])
        else:
            # Keep prev_tail byte-exact (no strip) so the overlap is a true
            # substring of both chunks — citation/debug tooling relies on it.
            merged = f"{prev_tail} {packed[i]}"
            result.append(merged)
    return result


def _pack_page(text: str, *, size: int, overlap: int) -> list[str]:
    """Chunk one page's text: paragraphs → sentences → packing."""
    paragraphs = _split_paragraphs(text)
    units: list[str] = []
    for para in paragraphs:
        if len(para) <= size:
            units.append(para)
        else:
            units.extend(_split_sentences(para))
    # Pack to size-overlap so that prepending the previous chunk's tail in
    # _expand_with_overlap keeps every chunk within CHUNK_SIZE (PRD §13.3).
    pack_size = max(size - overlap - 1, size // 2)
    packed = _pack_units(units, size=pack_size, overlap=0)
    return _expand_with_overlap(packed, overlap=overlap)


def _merge_short_pages(pages: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
    """Merge runs of short pages with the following page for context (§13.3).

    Returns (page_start, page_end, text) tuples. Merging only affects chunk
    context; both page numbers are kept so citations can name either page.
    """
    merged: list[tuple[int, int, str]] = []
    i = 0
    while i < len(pages):
        page_no, text = pages[i]
        start_page = page_no
        end_page = page_no
        combined = text
        # Absorb following short pages (and stop at the first long page,
        # which is absorbed as the terminator of this merge group).
        while len(combined) < SHORT_PAGE_CHARS and i + 1 < len(pages):
            i += 1
            next_no, next_text = pages[i]
            combined = f"{combined}\n\n{next_text}".strip()
            end_page = next_no
        merged.append((start_page, end_page, combined))
        i += 1
    return merged


def chunk_document(pages: list[tuple[int, str]]) -> list[Chunk]:
    """Chunk cleaned per-page text into page-aware chunks.

    Args:
        pages: list of (page_number, cleaned_text) in page order.

    Returns:
        Chunks with sequential ``chunk_index`` and page ranges. Never spans
        across a page boundary except for documented short-page merging.
    """
    settings = get_settings()
    size = settings.chunk_size
    overlap = min(settings.chunk_overlap, size // 2)

    chunks: list[Chunk] = []
    index = 0
    for start_page, end_page, text in _merge_short_pages(pages):
        if not text.strip():
            continue
        for piece in _pack_page(text, size=size, overlap=overlap):
            chunks.append(
                Chunk(
                    chunk_index=index,
                    page_start=start_page,
                    page_end=end_page,
                    text=piece,
                )
            )
            index += 1
    return chunks
