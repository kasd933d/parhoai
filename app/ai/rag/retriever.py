"""Vector retrieval with NumPy cosine similarity (PRD §13.4, §12.1).

A document has ≤ ~600 chunks, so brute-force dot product on L2-normalised
float32 vectors takes milliseconds — no vector DB needed. The
:class:`VectorStore` interface allows a pgvector/Chroma implementation later.

M10 stretch (PRD §13.4): searches accept optional :class:`RerankOptions` for
MMR diversity re-ranking and BM25 keyword fusion — both applied *after* the
relevance gate so FR-CHAT-4 behaviour is unchanged.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from app.ai.rag.ranking import RerankOptions, rank_candidates
from app.core.config import get_settings
from app.core.types import SourceCitation
from app.db.engine import session_scope
from app.db.repositories import chunks as chunks_repo


@dataclass
class RetrievedChunk:
    """One retrieved chunk with its similarity score."""

    chunk_id: str
    page_start: int
    page_end: int
    text: str
    score: float

    @property
    def pages(self) -> list[int]:
        """All pages covered by this chunk (short-page merging may span two)."""
        return list(range(self.page_start, self.page_end + 1))


class VectorStore(Protocol):
    """Storage + search contract for embeddings (PRD §12.1)."""

    def search(
        self,
        document_id: uuid.UUID,
        query_vector: Sequence[float],
        top_k: int,
        options: RerankOptions | None = None,
    ) -> list[RetrievedChunk]:
        """Return the top-k most similar chunks for a document."""
        ...


class SqlNumpyVectorStore:
    """Loads a document's chunks from SQL and ranks them with NumPy."""

    def search(
        self,
        document_id: uuid.UUID,
        query_vector: Sequence[float],
        top_k: int,
        options: RerankOptions | None = None,
    ) -> list[RetrievedChunk]:
        with session_scope() as session:
            rows = chunks_repo.get_all_for_document(session, document_id)
            if not rows:
                return []
            # (N, dim) matrix of stored embeddings, L2-normalised at write time.
            matrix = np.vstack([chunks_repo.bytes_to_vector(r.embedding) for r in rows]).astype(
                np.float32
            )
            query = np.asarray(query_vector, dtype=np.float32)
            qnorm = float(np.linalg.norm(query))
            if qnorm > 0:
                query = query / qnorm
            # Cosine similarity == dot product for normalised vectors.
            scores = matrix @ query
            order = rank_candidates(matrix, query, scores, [r.text for r in rows], top_k, options)
            return [
                RetrievedChunk(
                    chunk_id=str(rows[i].id),
                    page_start=rows[i].page_start,
                    page_end=rows[i].page_end,
                    text=rows[i].text,
                    score=float(scores[i]),
                )
                for i in order
            ]


class InMemoryVectorStore:
    """Test-friendly store over pre-built vectors (no database).

    Build with :func:`make_in_memory_store` passing (chunk, vector) pairs.
    """

    def __init__(self, items: list[tuple[RetrievedChunk, Sequence[float]]] | None = None) -> None:
        pairs = items or []
        self._chunks = [c for c, _ in pairs]
        if pairs:
            self._matrix = np.vstack([np.asarray(v, dtype=np.float32) for _, v in pairs])
        else:
            self._matrix = np.zeros((0, 0), dtype=np.float32)
        self._normalise()

    def _normalise(self) -> None:
        if self._matrix.size:
            norms = np.linalg.norm(self._matrix, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            self._matrix = self._matrix / norms

    def search(
        self,
        document_id: uuid.UUID,
        query_vector: Sequence[float],
        top_k: int,
        options: RerankOptions | None = None,
    ) -> list[RetrievedChunk]:
        if not self._chunks:
            return []
        query = np.asarray(query_vector, dtype=np.float32)
        qnorm = float(np.linalg.norm(query))
        if qnorm > 0:
            query = query / qnorm
        scores = self._matrix @ query
        order = rank_candidates(
            self._matrix, query, scores, [c.text for c in self._chunks], top_k, options
        )
        return [
            RetrievedChunk(
                chunk_id=self._chunks[i].chunk_id,
                page_start=self._chunks[i].page_start,
                page_end=self._chunks[i].page_end,
                text=self._chunks[i].text,
                score=float(scores[i]),
            )
            for i in order
        ]


def make_in_memory_store(
    items: list[tuple[RetrievedChunk, Sequence[float]]],
) -> InMemoryVectorStore:
    """Build an in-memory store from (chunk, vector) pairs (tests)."""
    return InMemoryVectorStore(items)


def retrieve(
    document_id: uuid.UUID,
    query_vector: Sequence[float],
    *,
    store: VectorStore | None = None,
    top_k: int | None = None,
    min_similarity: float | None = None,
    query_text: str | None = None,
) -> list[RetrievedChunk]:
    """Retrieve top-k chunks, applying the relevance gate (PRD §13.4).

    Chunks scoring below ``min_similarity`` are dropped — the chat service then
    answers with the not-found template instead of hallucinating (FR-CHAT-4).

    M10 stretch features come from settings: ``RETRIEVAL_MMR_LAMBDA`` (< 1.0
    enables MMR diversity re-ranking) and ``RETRIEVAL_HYBRID`` (BM25 keyword
    fusion — needs ``query_text``, the standalone query).
    """
    settings = get_settings()
    k = top_k if top_k is not None else settings.top_k
    gate = min_similarity if min_similarity is not None else settings.min_similarity
    options = RerankOptions(
        mmr_lambda=settings.retrieval_mmr_lambda,
        hybrid=settings.retrieval_hybrid,
        query_text=query_text,
        candidate_pool=settings.retrieval_candidate_pool,
        min_score=gate,
    )
    vector_store = store or SqlNumpyVectorStore()
    results = vector_store.search(document_id, query_vector, k, options)
    return [r for r in results if r.score >= gate]


def to_citations(chunks: list[RetrievedChunk], snippet_len: int = 300) -> list[SourceCitation]:
    """Convert retrieved chunks into display citations (≤300-char snippets)."""
    citations: list[SourceCitation] = []
    seen_pages: set[int] = set()
    for chunk in chunks:
        page = chunk.page_start
        if page in seen_pages:
            continue
        seen_pages.add(page)
        citations.append(
            SourceCitation(
                chunk_id=chunk.chunk_id,
                page=page,
                score=max(0.0, min(1.0, chunk.score)),
                snippet=chunk.text[:snippet_len],
            )
        )
    return citations
