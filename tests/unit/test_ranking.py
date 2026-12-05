"""M10 retrieval re-ranking tests: MMR + BM25 hybrid fusion (PRD §13.4).

All tests are deterministic — hand-made vectors and a fixed keyword corpus,
no API key, no database.
"""

from __future__ import annotations

import uuid

import numpy as np

from app.ai.rag.ranking import (
    RerankOptions,
    bm25_order,
    mmr_select,
    rank_candidates,
    rrf_fuse,
)
from app.ai.rag.retriever import RetrievedChunk, make_in_memory_store, retrieve


def _chunk(cid: str, page: int, text: str = "text") -> RetrievedChunk:
    return RetrievedChunk(chunk_id=cid, page_start=page, page_end=page, text=text, score=0.0)


# --------------------------------------------------------------------------- #
# MMR (PRD §13.4 "MMR re-ranking to avoid near-duplicate chunks")
# --------------------------------------------------------------------------- #
def test_mmr_lambda_one_is_plain_relevance_order() -> None:
    matrix = np.array([[1.0, 0.0], [0.7, 0.7], [0.0, 1.0]])
    query = np.array([1.0, 0.0])
    picked = mmr_select(matrix, query, [0, 1, 2], top_k=3, mmr_lambda=1.0)
    assert picked == [0, 1, 2]


def test_mmr_skips_near_duplicate_at_low_lambda() -> None:
    """With diversity weighted up, the second identical chunk is skipped."""
    # A == B (identical), C distinct and orthogonal to the query.
    matrix = np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    query = np.array([1.0, 0.0])
    picked = mmr_select(matrix, query, [0, 1, 2], top_k=2, mmr_lambda=0.4)
    assert picked == [0, 2]  # duplicate (index 1) loses to the diverse chunk


def test_mmr_relevance_dominates_at_high_lambda() -> None:
    """λ=0.6 keeps the near-duplicate: relevance outweighs the penalty."""
    matrix = np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    query = np.array([1.0, 0.0])
    picked = mmr_select(matrix, query, [0, 1, 2], top_k=2, mmr_lambda=0.6)
    assert picked == [0, 1]


def test_mmr_edge_cases() -> None:
    matrix = np.array([[1.0, 0.0], [0.0, 1.0]])
    query = np.array([1.0, 0.0])
    assert mmr_select(matrix, query, [], top_k=2, mmr_lambda=0.5) == []
    assert mmr_select(matrix, query, [0, 1], top_k=0, mmr_lambda=0.5) == []
    assert mmr_select(matrix, query, [0, 1], top_k=5, mmr_lambda=0.5) == [0, 1]


# --------------------------------------------------------------------------- #
# BM25 + reciprocal-rank fusion (PRD §13.4 "hybrid improvement")
# --------------------------------------------------------------------------- #
def test_bm25_order_puts_exact_term_first() -> None:
    texts = [
        "The mitochondria is the powerhouse of the cell",
        "Cells contain organelles that keep organisms alive",
        "Energy molecules power every living process",
    ]
    order = bm25_order(texts, "where is the mitochondria")
    assert order[0] == 0
    assert sorted(order) == [0, 1, 2]  # a full permutation


def test_bm25_fallback_without_tokens_returns_corpus_order() -> None:
    texts = ["alpha beta", "gamma delta"]
    assert bm25_order(texts, "") == [0, 1]
    assert bm25_order([], "query") == []


def test_rrf_fuse_promotes_item_strong_in_both_lists() -> None:
    # Item 1 ranks high in BOTH lists → stays first; item 3 is last in the
    # primary but first in the secondary → lifted from last to second.
    fused = rrf_fuse([1, 0, 2, 3], [3, 1, 0, 2], k=4)
    assert fused == [1, 3, 0, 2]
    assert sorted(fused) == [0, 1, 2, 3]  # still a full permutation


def test_rrf_fuse_ties_keep_primary_order() -> None:
    fused = rrf_fuse([2, 0, 1], [1, 0, 2], k=3)
    # Items 2 and 1 tie on score → primary (cosine) order decides.
    assert fused == [2, 1, 0]


def test_rank_candidates_plain_path_without_options() -> None:
    matrix = np.array([[1.0, 0.0], [0.0, 1.0]])
    query = np.array([1.0, 0.0])
    scores = np.array([0.9, 0.2])
    assert rank_candidates(matrix, query, scores, ["a", "b"], 1, None) == [0]


def test_rank_candidates_hybrid_promotes_exact_term_chunk() -> None:
    """Fusion reorders within the pool: the BM25 hit climbs above cosine #2."""
    matrix = np.zeros((3, 2))  # unused (MMR off), but rank_candidates needs it
    query = np.array([1.0, 0.0])
    scores = np.array([0.5, 0.9, 0.7])  # cosine order: 1, 2, 0
    texts = [
        "The mitochondria is the powerhouse of the cell",
        "Cells contain organelles that keep organisms alive",
        "Energy molecules power every living process",
    ]
    plain = rank_candidates(matrix, query, scores, texts, 3, None)
    assert plain == [1, 2, 0]
    opts = RerankOptions(hybrid=True, query_text="where is the mitochondria", mmr_lambda=1.0)
    fused = rank_candidates(matrix, query, scores, texts, 3, opts)
    assert fused == [1, 0, 2]  # chunk 0 promoted from last to second


def test_hybrid_without_query_text_is_a_no_op() -> None:
    assert RerankOptions(hybrid=True).needs_rerank is False
    assert RerankOptions(hybrid=True, query_text="q").needs_rerank is True
    assert RerankOptions(mmr_lambda=0.7).needs_rerank is True
    assert RerankOptions().needs_rerank is False


def test_gate_runs_before_reranking() -> None:
    """FR-CHAT-4: below-gate chunks can never re-enter via MMR or fusion."""
    matrix = np.array([[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]])
    query = np.array([1.0, 0.0])
    scores = np.array([0.9, 0.5, 0.8])  # index 1 is below the gate
    opts = RerankOptions(mmr_lambda=0.4, hybrid=True, query_text="mitochondria", min_score=0.6)
    picked = rank_candidates(matrix, query, scores, ["a", "b", "c"], 3, opts)
    assert 1 not in picked
    assert all(float(scores[i]) >= 0.6 for i in picked)


# --------------------------------------------------------------------------- #
# retrieve() wiring (settings → options)
# --------------------------------------------------------------------------- #
def _three_chunk_store():
    """Store whose cosine scores for query [1, 0] are 0.5 / 0.9 / 0.7."""
    items = [
        (_chunk("t0", 1, "The mitochondria is the powerhouse of the cell"), [0.5, 0.8660254]),
        (_chunk("t1", 2, "Cells contain organelles that keep organisms alive"), [0.9, 0.43588989]),
        (_chunk("t2", 3, "Energy molecules power every living process"), [0.7, 0.71414284]),
    ]
    return make_in_memory_store(items), [1.0, 0.0]


def test_retrieve_hybrid_fusion_uses_query_text(monkeypatch) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(
        "app.ai.rag.retriever.get_settings",
        lambda: settings.model_copy(
            update={"retrieval_hybrid": True, "retrieval_mmr_lambda": 1.0, "min_similarity": 0.0}
        ),
    )
    store, query = _three_chunk_store()
    # Cosine alone: t1, t2, t0 — with hybrid the BM25 hit (t0) climbs to 2nd.
    plain = store.search(uuid.uuid4(), query, 3)
    assert [c.chunk_id for c in plain] == ["t1", "t2", "t0"]
    kept = retrieve(uuid.uuid4(), query, store=store, top_k=3, query_text="mitochondria")
    assert [c.chunk_id for c in kept] == ["t1", "t0", "t2"]
    assert all(c.score >= 0.0 for c in kept)  # cosine gate still enforced


def test_retrieve_mmr_diversity_comes_from_settings(monkeypatch) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(
        "app.ai.rag.retriever.get_settings",
        lambda: settings.model_copy(
            update={"retrieval_mmr_lambda": 0.4, "retrieval_hybrid": False, "min_similarity": 0.0}
        ),
    )
    items = [
        (_chunk("a", 1), [1.0, 0.0]),
        (_chunk("b", 2), [1.0, 0.0]),  # near-duplicate of "a"
        (_chunk("c", 3), [0.0, 1.0]),
    ]
    store = make_in_memory_store(items)
    kept = retrieve(uuid.uuid4(), [1.0, 0.0], store=store, top_k=2)
    assert [c.chunk_id for c in kept] == ["a", "c"]  # duplicate skipped


def test_m10_settings_defaults() -> None:
    from app.core.config import get_settings

    settings = get_settings()
    assert settings.retrieval_mmr_lambda == 0.7  # MMR on by default (M10)
    assert settings.retrieval_hybrid is False  # PRD: only if tests show misses
    assert settings.retrieval_candidate_pool == 30
