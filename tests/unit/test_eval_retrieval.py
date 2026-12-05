"""Tests for scripts/eval_retrieval.py — the V10 retrieval-quality harness (PRD §18.2).

The script is loaded by file path (scripts/ is not a package). Tests run the
deterministic offline mode only: no API key, no network.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "eval_retrieval.py"


def _load_module():
    import sys

    spec = importlib.util.spec_from_file_location("eval_retrieval", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Register before exec: @dataclass resolves annotations via sys.modules.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


eval_retrieval = _load_module()


def test_fixture_has_20_qa_pairs_and_out_of_doc_questions():
    """PRD §18.2 fixes the eval at 20 Q/A pairs plus an out-of-doc set."""
    assert len(eval_retrieval.QA_PAIRS) == 20
    assert len(eval_retrieval.OUT_OF_DOC_QUESTIONS) >= 20
    # Every pair: non-empty question/answer and a page inside the fixture.
    pages = {p for p, _ in eval_retrieval.FIXTURE_PAGES}
    for question, answer, page in eval_retrieval.QA_PAIRS:
        assert question.strip() and answer.strip()
        assert page in pages


def test_every_qa_answer_actually_appears_in_fixture():
    """A gold answer missing from the fixture would silently deflate recall."""
    joined = " ".join(text.lower() for _, text in eval_retrieval.FIXTURE_PAGES)
    for _question, answer, _page in eval_retrieval.QA_PAIRS:
        assert answer.lower() in joined, f"answer {answer!r} not in fixture"


def test_out_of_doc_questions_not_answerable_from_fixture():
    """Out-of-doc questions must have no gold chunk (else target 2 is rigged)."""
    joined = " ".join(text.lower() for _, text in eval_retrieval.FIXTURE_PAGES)
    for question in eval_retrieval.OUT_OF_DOC_QUESTIONS:
        assert question.lower() not in joined


def test_offline_embedder_is_deterministic_and_normalised():
    """D16: offline mode must be reproducible run-to-run (no randomness)."""
    emb = eval_retrieval.OfflineBagOfWordsEmbedder()
    a = emb.embed_query("photosynthesis happens in chloroplasts")
    b = emb.embed_query("photosynthesis happens in chloroplasts")
    assert a == b
    # L2-normalised: cosine similarity == dot product, bounded by 1.
    assert abs(sum(x * x for x in a) - 1.0) < 1e-9
    # Different texts → different vectors.
    c = emb.embed_query("the heart pumps blood through arteries")
    assert a != c


def test_evaluate_config_meets_prd_targets_offline():
    """End-to-end offline run at defaults: recall@5 and gate must pass.

    Offline BoW is lexical, so the gate it needs (0.45) differs from the
    production default (0.35) — the assertion is on the PRD *targets*, not on
    the default config, since only a --mode real run can confirm 0.35 (V10).
    """
    emb = eval_retrieval.OfflineBagOfWordsEmbedder()
    result = eval_retrieval.evaluate_config(
        emb, chunk_size=1000, min_similarity=0.45
    )
    assert result.n_chunks > 0
    assert result.recall_at_5 >= eval_retrieval.TARGET_RECALL_AT_5
    assert result.out_of_doc_below >= eval_retrieval.TARGET_OUT_OF_DOC_BELOW
    assert result.passes


def test_recall_is_perfect_at_every_swept_chunk_size():
    """Chunking must not lose gold facts at 500/1000/1500 chars (§13.3)."""
    emb = eval_retrieval.OfflineBagOfWordsEmbedder()
    for size in eval_retrieval.DEFAULT_CHUNK_SIZES:
        result = eval_retrieval.evaluate_config(
            emb, chunk_size=size, min_similarity=0.45
        )
        assert result.recall_at_5 == 1.0, f"misses at chunk_size={size}"


def test_best_config_prefers_passing_config_near_defaults():
    r = eval_retrieval.ConfigResult(1000, 0.45, 8, 1.0, 0.95)
    r2 = eval_retrieval.ConfigResult(500, 0.55, 11, 1.0, 1.0)
    r3 = eval_retrieval.ConfigResult(1500, 0.15, 8, 0.5, 1.0)  # fails recall
    chosen = eval_retrieval.best_config([r3, r2, r])
    assert chosen is r  # passing + closest to (1000, 0.35)
    assert eval_retrieval.best_config([r3]) is None


def test_main_offline_exit_zero_and_json(tmp_path, capsys):
    """CLI contract: exit 0 on PASS; --json writes parseable results."""
    out = tmp_path / "eval.json"
    code = eval_retrieval.main(
        ["--mode", "offline", "--json", str(out)]
    )
    assert code == 0
    assert "RESULT: PASS" in capsys.readouterr().out
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["chosen"]["recall_at_5"] >= 0.9
    assert len(payload["results"]) == (
        len(eval_retrieval.DEFAULT_CHUNK_SIZES)
        * len(eval_retrieval.DEFAULT_MIN_SIMILARITIES)
    )


def test_main_fails_when_targets_cannot_be_met(capsys):
    """A gate that lets out-of-doc questions through must exit 1 (FR-CHAT-4)."""
    code = eval_retrieval.main(
        ["--mode", "offline", "--min-similarities", "0.05"]
    )
    assert code == 1
    assert "RESULT: FAIL" in capsys.readouterr().out


@pytest.mark.parametrize("size", [500, 1000, 1500])
def test_settings_chunk_size_restored_after_eval(size):
    """evaluate_config must not leak its chunk_size override into settings."""
    from app.core.config import get_settings

    emb = eval_retrieval.OfflineBagOfWordsEmbedder()
    before = get_settings().chunk_size
    eval_retrieval.evaluate_config(emb, chunk_size=size, min_similarity=0.45)
    assert get_settings().chunk_size == before
