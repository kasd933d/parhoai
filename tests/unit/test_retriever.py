"""Retriever tests: cosine ranking + relevance gate (PRD §13.4, §18.3)."""

from __future__ import annotations

import uuid

import numpy as np

from app.ai.rag.retriever import (
    RetrievedChunk,
    make_in_memory_store,
    retrieve,
    to_citations,
)


def _chunk(cid: str, page: int, text: str = "text") -> RetrievedChunk:
    return RetrievedChunk(chunk_id=cid, page_start=page, page_end=page, text=text, score=0.0)


def test_cosine_ranking_order() -> None:
    """Hand-made vectors: the most similar chunk ranks first."""
    items = [
        (_chunk("a", 1), [1.0, 0.0, 0.0]),
        (_chunk("b", 2), [0.0, 1.0, 0.0]),
        (_chunk("c", 3), [0.7, 0.7, 0.0]),
    ]
    store = make_in_memory_store(items)
    results = store.search(uuid.uuid4(), [1.0, 0.0, 0.0], top_k=3)
    assert [r.chunk_id for r in results] == ["a", "c", "b"]
    assert results[0].score > results[1].score > results[2].score


def test_top_k_limits_results() -> None:
    items = [(_chunk(str(i), i + 1), [1.0, float(i)]) for i in range(10)]
    store = make_in_memory_store(items)
    results = store.search(uuid.uuid4(), [1.0, 0.0], top_k=4)
    assert len(results) == 4


def test_relevance_gate_drops_low_scores() -> None:
    """Chunks below min_similarity are dropped (FR-CHAT-4 gate)."""
    items = [
        (_chunk("near", 1), [1.0, 0.0]),
        (_chunk("far", 2), [0.0, 1.0]),  # cosine ~0 with query below
    ]
    store = make_in_memory_store(items)
    kept = retrieve(uuid.uuid4(), [1.0, 0.0], store=store, top_k=5, min_similarity=0.5)
    assert [c.chunk_id for c in kept] == ["near"]


def test_retrieve_empty_document() -> None:
    store = make_in_memory_store([])
    assert retrieve(uuid.uuid4(), [1.0, 0.0], store=store) == []


def test_score_is_normalised_0_1() -> None:
    items = [(_chunk("a", 1), [1.0, 0.0])]
    store = make_in_memory_store(items)
    results = store.search(uuid.uuid4(), [1.0, 0.0], top_k=1)
    assert 0.0 <= results[0].score <= 1.0
    assert abs(results[0].score - 1.0) < 1e-5


def test_to_citations_deduplicates_pages_and_caps_snippet() -> None:
    chunks = [
        RetrievedChunk(chunk_id="x", page_start=4, page_end=4, text="a" * 500, score=0.9),
        RetrievedChunk(chunk_id="y", page_start=4, page_end=4, text="dup page", score=0.8),
        RetrievedChunk(chunk_id="z", page_start=7, page_end=7, text="b" * 100, score=0.7),
    ]
    citations = to_citations(chunks)
    assert [c.page for c in citations] == [4, 7]  # page 4 deduped
    assert all(len(c.snippet) <= 300 for c in citations)
    assert all(0.0 <= c.score <= 1.0 for c in citations)


def test_vector_serialisation_roundtrip() -> None:
    """PRD §14: float32 bytes ↔ vector, L2-normalised on store."""
    from app.db.repositories.chunks import bytes_to_vector, vector_to_bytes

    vec = [3.0, 4.0, 0.0]
    blob = vector_to_bytes(vec)
    restored = bytes_to_vector(blob)
    assert restored.dtype == np.float32
    norm = float(np.linalg.norm(restored))
    assert abs(norm - 1.0) < 1e-5  # normalised
