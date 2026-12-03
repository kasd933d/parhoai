"""Chunker tests (PRD §18.3: size, overlap, page boundaries)."""

from __future__ import annotations

from app.ai.rag.chunker import chunk_document


def _long_page(page_no: int, words: int = 400) -> tuple[int, str]:
    text = " ".join(f"word{i} sentence about topic{i % 5}." for i in range(words))
    return page_no, text


def test_no_chunk_exceeds_size_by_tolerance() -> None:
    """Chunks stay near CHUNK_SIZE (a single oversized sentence may exceed)."""
    from app.core.config import get_settings

    size = get_settings().chunk_size
    pages = [_long_page(1), _long_page(2)]
    chunks = chunk_document(pages)
    # Sentences in these fixtures are short, so hard-split never triggers.
    assert all(len(c.text) <= size + 1 for c in chunks)


def test_chunks_never_span_pages() -> None:
    """MVP guarantee: page_start == page_end for normal (non-short) pages."""
    pages = [_long_page(1), _long_page(2), _long_page(3)]
    chunks = chunk_document(pages)
    assert chunks
    for c in chunks:
        assert c.page_start == c.page_end, "chunk crossed a page boundary"
    # Every page contributes at least one chunk.
    assert {c.page_start for c in chunks} == {1, 2, 3}


def test_chunk_indexes_sequential() -> None:
    chunks = chunk_document([_long_page(1), _long_page(2)])
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_overlap_between_chunks() -> None:
    """Consecutive chunks on one page share some trailing/leading context."""
    chunks = chunk_document([_long_page(1, words=600)])
    assert len(chunks) >= 2
    # Overlap: the tail of chunk N appears inside chunk N+1.
    tail = chunks[0].text[-150:]
    assert tail in chunks[1].text or chunks[1].text[:150] in chunks[0].text[-300:]


def test_empty_text_yields_no_chunks() -> None:
    assert chunk_document([(1, ""), (2, "   \n  ")]) == []


def test_short_page_merged_with_next_keeps_both_pages() -> None:
    """Short pages merge for context but keep page_start/page_end (§13.3)."""
    short = [(1, "Tiny page."), (2, "Also tiny."), (3, "x" * 600)]
    chunks = chunk_document(short)
    assert chunks
    merged = [c for c in chunks if c.page_start == 1]
    assert merged, "short page should be merged into a chunk"
    assert merged[0].page_end >= 2, "both pages must be cited"
    assert merged[0].page_start == 1


def test_char_count_property() -> None:
    chunks = chunk_document([_long_page(1)])
    assert all(c.char_count == len(c.text) for c in chunks)
