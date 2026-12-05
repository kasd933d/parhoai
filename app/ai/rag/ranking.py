"""Retrieval re-ranking — MMR + BM25 hybrid fusion (PRD §13.4, milestone M10).

Pure NumPy/keyword functions shared by every vector store so each knob is
unit-testable without a database:

* :func:`mmr_select` — Maximal Marginal Relevance: penalises chunks that are
  near-duplicates of already-selected ones (PRD §13.4 "MMR re-ranking").
* :func:`bm25_order` + :func:`rrf_fuse` — keyword score fusion for exact-term
  queries via ``rank_bm25`` and reciprocal-rank fusion (PRD §13.4 "hybrid
  improvement … only if retrieval tests show misses" — gated by
  ``RETRIEVAL_HYBRID``).

Invariants (FR-CHAT-4): the relevance gate runs on the **cosine** score and
before any re-ranking, so a re-ranked result can never fall below
``MIN_SIMILARITY`` and fusion never lets an irrelevant chunk through.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from app.core.logging import get_logger

log = get_logger(__name__)

#: Token pattern for the BM25 keyword scorer (lower-case words/digits).
_TOKEN_RE = re.compile(r"[a-z0-9']+")
#: Reciprocal-rank-fusion constant (Cormack et al. — standard value 60).
_RRF_K = 60


@dataclass(frozen=True)
class RerankOptions:
    """Knobs for one retrieval call (M10 stretch features, PRD §13.4)."""

    #: 1.0 → plain cosine ordering (MMR off); lower values penalise duplicates.
    mmr_lambda: float = 1.0
    #: Fuse BM25 keyword ranks with cosine ranks (needs ``query_text``).
    hybrid: bool = False
    #: The user's (standalone) query text — enables hybrid fusion.
    query_text: str | None = None
    #: Cosine top-N considered when re-ranking.
    candidate_pool: int = 30
    #: Cosine gate applied *before* re-ranking (FR-CHAT-4).
    min_score: float | None = None

    @property
    def needs_rerank(self) -> bool:
        """True when any stretch feature is active for this call."""
        return self.mmr_lambda < 1.0 or (self.hybrid and bool(self.query_text))


def mmr_select(
    matrix: np.ndarray,
    query: np.ndarray,
    candidates: list[int],
    top_k: int,
    mmr_lambda: float,
) -> list[int]:
    """Greedy MMR selection over L2-normalised vectors.

    Each step maximises ``λ·sim(query, chunk) − (1−λ)·max sim(chunk, selected)``
    so near-duplicate chunks are skipped while relevance stays dominant.
    ``mmr_lambda >= 1.0`` degenerates to plain relevance order.
    """
    if top_k <= 0 or not candidates:
        return []
    if mmr_lambda >= 1.0 or len(candidates) == 1:
        return list(candidates)[:top_k]

    sim_query = matrix[candidates] @ query
    remaining = list(range(len(candidates)))
    selected_pos: list[int] = []
    picked: list[int] = []
    while remaining and len(picked) < top_k:
        best_pos = remaining[0]
        best_score = float("-inf")
        for pos in remaining:
            score = mmr_lambda * float(sim_query[pos])
            if selected_pos:
                redundancy = max(
                    float(matrix[candidates[pos]] @ matrix[candidates[s]]) for s in selected_pos
                )
                score -= (1.0 - mmr_lambda) * redundancy
            if score > best_score:
                best_score = score
                best_pos = pos
        picked.append(candidates[best_pos])
        remaining.remove(best_pos)
        selected_pos.append(best_pos)
    return picked


def bm25_order(texts: list[str], query_text: str, top_n: int | None = None) -> list[int]:
    """BM25 ranking of ``texts`` for ``query_text`` (index order = rank order).

    Falls back to corpus order when the optional ``rank_bm25`` dependency is
    missing or nothing tokenises — hybrid fusion then degrades to pure cosine.
    """
    tokenised = [_TOKEN_RE.findall(t.lower()) for t in texts]
    query_tokens = _TOKEN_RE.findall(query_text.lower())
    if not texts or not query_tokens or not any(tokenised):
        return list(range(len(texts)))
    try:
        from rank_bm25 import BM25Okapi
    except ImportError:  # pragma: no cover - dependency pinned in requirements.txt
        log.warning("rank_bm25 not installed; hybrid fusion disabled")
        return list(range(len(texts)))
    scores = BM25Okapi(tokenised).get_scores(query_tokens)
    order = np.argsort(-scores, kind="stable")
    ranked = [int(i) for i in order]
    return ranked if top_n is None else ranked[:top_n]


def rrf_fuse(primary: list[int], secondary: list[int], k: int) -> list[int]:
    """Reciprocal-rank fusion of two orderings of the same candidate set.

    ``score(d) = Σ 1/(60 + rank)`` over both lists — scale-free, so cosine and
    BM25 scores never need to be normalised against each other. Ties keep the
    primary (cosine) order.
    """
    if k <= 0:
        return []
    scores: dict[int, float] = {}
    for rank, idx in enumerate(primary):
        scores[idx] = scores.get(idx, 0.0) + 1.0 / (_RRF_K + rank + 1)
    for rank, idx in enumerate(secondary):
        scores[idx] = scores.get(idx, 0.0) + 1.0 / (_RRF_K + rank + 1)
    tie = {idx: rank for rank, idx in enumerate(primary)}
    fused = sorted(scores, key=lambda i: (-scores[i], tie.get(i, len(tie))))
    return fused[:k]


def rank_candidates(
    matrix: np.ndarray,
    query: np.ndarray,
    scores: np.ndarray,
    texts: list[str],
    top_k: int,
    options: RerankOptions | None,
) -> list[int]:
    """Return chunk indices for one search: cosine order, optionally re-ranked.

    Pipeline (FR-CHAT-4 safety): cosine ranking → candidate pool → relevance
    gate → BM25 fusion → MMR → top-k. Gating precedes re-ranking so a
    re-ranked result always keeps ``score >= min_score``.
    """
    if options is None or not options.needs_rerank:
        return [int(i) for i in np.argsort(-scores, kind="stable")[:top_k]]

    pool_size = max(top_k, options.candidate_pool)
    pool = [int(i) for i in np.argsort(-scores, kind="stable")[:pool_size]]
    if options.min_score is not None:
        pool = [i for i in pool if float(scores[i]) >= options.min_score]
    if not pool:
        return []

    if options.hybrid and options.query_text:
        keyword_rank = bm25_order(texts, options.query_text)
        keyword_pos = {idx: rank for rank, idx in enumerate(keyword_rank)}
        secondary = sorted(pool, key=lambda i: keyword_pos.get(i, len(keyword_pos)))
        pool = rrf_fuse(pool, secondary, len(pool))

    if options.mmr_lambda < 1.0:
        return mmr_select(matrix, query, pool, top_k, options.mmr_lambda)
    return pool[:top_k]
