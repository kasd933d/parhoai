#!/usr/bin/env python
"""Manual retrieval-quality eval (PRD §18.2, §21 — open item V10).

Measures the real chunking + retrieval pipeline against a fixture document
with known facts:

* **recall@5 on 20 Q/A pairs ≥ 0.9** (target from §18.2)
* **out-of-doc questions below MIN_SIMILARITY ≥ 90%** (same row)
* sweeps ``CHUNK_SIZE`` × ``MIN_SIMILARITY`` so V10 can record a tuned value

Two embedder modes (decision D16):

``--mode real``
    Uses the configured production embedder (``get_embedder()`` — Gemini when
    ``GOOGLE_API_KEY`` is set). This is the authoritative V10 measurement.
``--mode offline``
    Deterministic hashed bag-of-words embedder defined in this file. No API
    key, no network, no extra packages — validates the harness itself and
    gives a lexical baseline. Scores are **not** comparable to real embedding
    scores; thresholds tuned offline must be re-checked with ``--mode real``.

Usage::

    .\\.venv\\Scripts\\python.exe scripts/eval_retrieval.py --mode offline
    .\\.venv\\Scripts\\python.exe scripts/eval_retrieval.py --mode real
    .\\.venv\\Scripts\\python.exe scripts/eval_retrieval.py --mode auto --json docs/eval_retrieval.json

Exit code 0 = every PRD target met at the reported configuration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.rag.chunker import chunk_document  # noqa: E402
from app.ai.rag.ranking import RerankOptions  # noqa: E402
from app.ai.rag.retriever import (  # noqa: E402
    RetrievedChunk,
    make_in_memory_store,
    retrieve,
)
from app.core.config import get_settings  # noqa: E402

# PRD §18.2 targets for this eval.
TARGET_RECALL_AT_5 = 0.9
TARGET_OUT_OF_DOC_BELOW = 0.9
TOP_K = 5

# --------------------------------------------------------------------------- #
# Fixture: a small study document with known facts (8 pages, ~40 facts).
# Each page is plain text exactly as the cleaner would leave it.
# --------------------------------------------------------------------------- #

FIXTURE_PAGES: list[tuple[int, str]] = [
    (
        1,
        "Photosynthesis is the process by which green plants convert sunlight, "
        "water and carbon dioxide into glucose and oxygen. It takes place mainly "
        "in the chloroplasts of plant cells, which contain the green pigment "
        "chlorophyll. The light-dependent reactions happen in the thylakoid "
        "membrane and produce ATP and NADPH. The Calvin cycle takes place in the "
        "stroma and fixes carbon dioxide into sugar.",
    ),
    (
        2,
        "Cellular respiration occurs in the mitochondria, often called the "
        "powerhouse of the cell. Aerobic respiration uses oxygen to break down "
        "glucose and releases carbon dioxide and water. Anaerobic respiration in "
        "muscles produces lactic acid. The overall equation is one molecule of "
        "glucose plus six molecules of oxygen yielding six molecules of carbon "
        "dioxide and six molecules of water.",
    ),
    (
        3,
        "Newton's first law states that an object at rest stays at rest unless "
        "acted on by an external force. The second law states that force equals "
        "mass times acceleration. The third law states that for every action "
        "there is an equal and opposite reaction. Newton published his "
        "Principia Mathematica in 1687. The acceleration due to gravity on Earth "
        "is approximately 9.8 metres per second squared.",
    ),
    (
        4,
        "The Battle of Hastings was fought in 1066 between the Norman army of "
        "William the Conqueror and the English army of King Harold. William "
        "became king of England after his victory. The Domesday Book was "
        "compiled in 1086 to record land ownership. The Magna Carta was signed "
        "by King John in 1215 at Runnymede, limiting the power of the monarch.",
    ),
    (
        5,
        "The periodic table arranges chemical elements by increasing atomic "
        "number. Sodium has atomic number 11 and chlorine has atomic number 17. "
        "Sodium chloride, common table salt, forms when these elements react. "
        "Water boils at 100 degrees Celsius at standard atmospheric pressure and "
        "freezes at 0 degrees. Pure water has a pH of exactly 7.",
    ),
    (
        6,
        "The Amazon rainforest is the largest tropical rainforest in the world "
        "and produces a significant share of the world's oxygen. The Nile is "
        "widely regarded as the longest river in the world, flowing about 6,650 "
        "kilometres. Mount Everest is the tallest mountain above sea level at "
        "8,849 metres. The Sahara is the largest hot desert on Earth.",
    ),
    (
        7,
        "Python is a high-level programming language created by Guido van "
        "Rossum and first released in 1991. Variables in Python do not need "
        "declared types. A Python function is defined with the def keyword. The "
        "list comprehension syntax uses square brackets. Java was developed by "
        "James Gosling at Sun Microsystems and released in 1995.",
    ),
    (
        8,
        "The heart pumps blood through the circulatory system. Arteries carry "
        "blood away from the heart and veins carry blood back to the heart. The "
        "average adult human heart beats about 72 times per minute. Blood "
        "pressure is measured in millimetres of mercury and normal readings are "
        "around 120 over 80. Red blood cells carry oxygen using haemoglobin.",
    ),
]

# 20 Q/A pairs (PRD §18.2): question, answer fact, page where the fact lives.
QA_PAIRS: list[tuple[str, str, int]] = [
    ("Where do the light-dependent reactions of photosynthesis happen?", "thylakoid", 1),
    ("What pigment do plant cells contain for photosynthesis?", "chlorophyll", 1),
    ("What does the Calvin cycle fix into sugar?", "carbon dioxide", 1),
    ("Where in the cell does cellular respiration occur?", "mitochondria", 2),
    ("What is the powerhouse of the cell?", "powerhouse", 2),
    ("What acid do muscles produce during anaerobic respiration?", "lactic acid", 2),
    ("What did Newton publish in 1687?", "Principia Mathematica", 3),
    ("What is force equal to according to Newton's second law?", "mass times acceleration", 3),
    ("What is the acceleration due to gravity on Earth?", "9.8 metres", 3),
    ("In which year was the Battle of Hastings fought?", "1066", 4),
    ("Who signed the Magna Carta in 1215?", "King John", 4),
    ("In what year was the Domesday Book compiled?", "1086", 4),
    ("What is the atomic number of sodium?", "11", 5),
    ("At what temperature does water boil at standard pressure?", "100 degrees", 5),
    ("What is the pH of pure water?", "7", 5),
    ("Which river is widely regarded as the longest in the world?", "Nile", 6),
    ("How tall is Mount Everest above sea level?", "8,849 metres", 6),
    ("Who created the Python programming language?", "Guido van Rossum", 7),
    ("In what year was Java released?", "1995", 7),
    ("How many times per minute does the average adult heart beat?", "72 times", 8),
]

# Out-of-doc questions: none of these facts appear in FIXTURE_PAGES.
OUT_OF_DOC_QUESTIONS: list[str] = [
    "What is the recipe for chicken biryani?",
    "Who won the FIFA World Cup in 2018?",
    "How do I change a flat car tyre on the roadside?",
    "What is the capital city of Australia?",
    "How much does a ticket to Disneyland cost?",
    "What year was the first iPhone released?",
    "Who wrote the novel Pride and Prejudice?",
    "What is the boiling point of mercury in Celsius?",
    "How do I fix a leaking kitchen tap?",
    "Which planet is known as the Red Planet?",
    "What is the population of Tokyo in 2026?",
    "How many players are on a cricket team on the field?",
    "What does DNA stand for in biology?",
    "Who painted the Mona Lisa?",
    "What is the fastest land animal in the world?",
    "How do I back up my laptop to an external drive?",
    "What is the currency of Switzerland called?",
    "Which instrument has 88 keys?",
    "How many degrees are there in a right angle outside geometry?",
    "What is the airspeed velocity of an unladen swallow?",
]


# --------------------------------------------------------------------------- #
# Embedders
# --------------------------------------------------------------------------- #


class OfflineBagOfWordsEmbedder:
    """Deterministic hashed bag-of-words embedder (offline mode, D16).

    Not a semantic model — it measures lexical overlap, which is enough to
    validate the eval harness end-to-end without a key. Vectors are L2
    normalised so cosine similarity behaves like the production embedder.
    """

    name = "offline-bow"
    dimensions: int = 512

    _token_re = re.compile(r"[a-z0-9']+")

    def _vec(self, text: str) -> list[float]:
        counts: Counter[str] = Counter(self._token_re.findall(text.lower()))
        v = [0.0] * self.dimensions
        for token, tf in counts.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimensions
            # Sublinear TF keeps long chunks from dominating short queries.
            v[idx] += 1.0 + math.log(tf)
        norm = math.sqrt(sum(x * x for x in v))
        if norm > 0:
            v = [x / norm for x in v]
        return v

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


def resolve_embedder(mode: str):
    """Return ``(embedder, label)`` for the requested mode."""
    if mode == "offline":
        return OfflineBagOfWordsEmbedder(), "offline-bow (deterministic, lexical)"
    if mode == "real":
        from app.ai.factory import get_embedder

        embedder = _PacedEmbedder(get_embedder())
        model = getattr(embedder, "model", None) or getattr(embedder, "model_name", "default")
        return embedder, f"{embedder.name}:{model}"
    # auto: real when a key is configured, offline otherwise.
    settings = get_settings()
    if settings.embedding_key_configured:
        from app.ai.factory import get_embedder

        embedder = _PacedEmbedder(get_embedder())
        model = getattr(embedder, "model", None) or getattr(embedder, "model_name", "default")
        return embedder, f"{embedder.name}:{model}"
    return OfflineBagOfWordsEmbedder(), "offline-bow (auto-fallback: no API key)"


class _PacedEmbedder:
    """Real-API embedder proxy: caches vectors and waits out embed throttling.

    The free-tier embed metric allows 100 requests/minute and the sweep asks
    the same questions for every (chunk_size, gate) combination — identical
    inputs map to identical vectors, so caching is semantically neutral and
    cuts the run to ~30 calls. Any remaining 429 (Retry-After ~14 s, longer
    than the app's 8 s retry cap) is waited out here instead of aborting.
    """

    def __init__(self, inner, *, min_interval: float = 0.7, pause: float = 15.0, tries: int = 8):
        self._inner = inner
        self._min_interval = min_interval
        self._pause = pause
        self._tries = tries
        self._last = 0.0
        self._query_cache: dict[str, list[float]] = {}
        self._doc_cache: dict[tuple[str, ...], list[list[float]]] = {}

    def __getattr__(self, item):
        return getattr(self._inner, item)

    def _throttle(self) -> None:
        wait = self._min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _run(self, fn, arg):
        from app.core.errors import AIRateLimitedError

        for attempt in range(self._tries):
            self._throttle()
            try:
                return fn(arg)
            except AIRateLimitedError:
                if attempt == self._tries - 1:
                    raise
                print(f"embed throttled - pausing {self._pause:.0f}s (attempt {attempt + 1})")
                time.sleep(self._pause)

    def embed_query(self, text: str) -> list[float]:
        if text not in self._query_cache:
            self._query_cache[text] = self._run(self._inner.embed_query, text)
        return self._query_cache[text]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        key = tuple(texts)
        if key not in self._doc_cache:
            self._doc_cache[key] = self._run(self._inner.embed_documents, list(key))
        return self._doc_cache[key]


# --------------------------------------------------------------------------- #
# Eval core
# --------------------------------------------------------------------------- #


@dataclass
class ConfigResult:
    """Metrics for one (chunk_size, min_similarity) configuration."""

    chunk_size: int
    min_similarity: float
    n_chunks: int
    recall_at_5: float
    out_of_doc_below: float
    hits: int = 0
    out_below: int = 0
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def passes(self) -> bool:
        return (
            self.recall_at_5 >= TARGET_RECALL_AT_5
            and self.out_of_doc_below >= TARGET_OUT_OF_DOC_BELOW
        )


def _gold_chunks(chunks, answer: str) -> set[int]:
    """Indices of chunks containing the answer fact (case-insensitive)."""
    needle = answer.lower()
    return {i for i, c in enumerate(chunks) if needle in c.text.lower()}


def evaluate_config(
    embedder,
    *,
    chunk_size: int,
    min_similarity: float,
    top_k: int = TOP_K,
    hybrid: bool = False,
) -> ConfigResult:
    """Chunk the fixture at ``chunk_size``, embed, and score both targets.

    ``hybrid`` measures the M10 BM25+cosine fusion (``--hybrid``) on the
    recall target only: the out-of-doc gate runs on cosine scores *before*
    fusion, so hybrid cannot change it.
    """
    settings = get_settings()
    # Evaluate chunking at the requested size without mutating global config:
    # chunk_document reads size/overlap from settings each call, so we point
    # settings at the requested size for the duration of this chunking call.
    original_size = settings.chunk_size
    settings.chunk_size = chunk_size
    try:
        chunks = chunk_document(FIXTURE_PAGES)
    finally:
        settings.chunk_size = original_size

    vectors = embedder.embed_documents([c.text for c in chunks])
    doc_id = uuid.uuid4()
    store = make_in_memory_store(
        [
            (
                RetrievedChunk(
                    chunk_id=str(c.chunk_index),
                    page_start=c.page_start,
                    page_end=c.page_end,
                    text=c.text,
                    score=0.0,
                ),
                vec,
            )
            for c, vec in zip(chunks, vectors, strict=True)
        ]
    )

    # Target 1: recall@5 over the 20 Q/A pairs (gold chunk in top-k, ungated).
    hits = 0
    miss_details: list[dict[str, Any]] = []
    for question, answer, page in QA_PAIRS:
        qvec = embedder.embed_query(question)
        opts = RerankOptions(hybrid=True, query_text=question, mmr_lambda=1.0) if hybrid else None
        results = store.search(doc_id, qvec, top_k, opts)
        gold = _gold_chunks(chunks, answer)
        if not gold:
            miss_details.append({"question": question, "error": "answer not in any chunk"})
            continue
        top_ids = {int(r.chunk_id) for r in results}
        if top_ids & gold:
            hits += 1
        else:
            miss_details.append(
                {
                    "question": question,
                    "answer": answer,
                    "expected_page": page,
                    "top_pages": [r.page_start for r in results],
                    "top_scores": [round(r.score, 3) for r in results],
                }
            )

    # Target 2: out-of-doc questions the real relevance gate refuses
    # (retrieve() returns [] when every score < min_similarity — FR-CHAT-4).
    out_below = 0
    out_scores: list[float] = []
    for question in OUT_OF_DOC_QUESTIONS:
        qvec = embedder.embed_query(question)
        raw = store.search(doc_id, qvec, 1)
        best = raw[0].score if raw else 0.0
        out_scores.append(best)
        gated = retrieve(doc_id, qvec, store=store, top_k=top_k, min_similarity=min_similarity)
        if not gated:
            out_below += 1

    n_qa = len(QA_PAIRS)
    n_out = len(OUT_OF_DOC_QUESTIONS)
    return ConfigResult(
        chunk_size=chunk_size,
        min_similarity=min_similarity,
        n_chunks=len(chunks),
        recall_at_5=hits / n_qa,
        out_of_doc_below=out_below / n_out,
        hits=hits,
        out_below=out_below,
        details={
            "misses": miss_details,
            "out_of_doc_scores": [round(s, 3) for s in out_scores],
            "out_of_doc_max": round(max(out_scores), 3) if out_scores else 0.0,
            "hybrid": hybrid,
            "gold_top1_pages": _top1_pages(embedder, store, doc_id, chunks, hybrid=hybrid),
        },
    )


def _top1_pages(embedder, store, doc_id, chunks, hybrid: bool = False) -> list[int]:
    """Page of the top-1 chunk for each QA question (citation sanity)."""
    pages: list[int] = []
    for question, _answer, _page in QA_PAIRS:
        opts = RerankOptions(hybrid=True, query_text=question, mmr_lambda=1.0) if hybrid else None
        results = store.search(doc_id, embedder.embed_query(question), 1, opts)
        pages.append(results[0].page_start if results else -1)
    return pages


# --------------------------------------------------------------------------- #
# Sweep + reporting
# --------------------------------------------------------------------------- #

DEFAULT_CHUNK_SIZES = [500, 1000, 1500]
DEFAULT_MIN_SIMILARITIES = [0.15, 0.25, 0.35, 0.45, 0.55]


def run_sweep(
    embedder,
    *,
    chunk_sizes: list[int],
    min_similarities: list[float],
    hybrid: bool = False,
) -> list[ConfigResult]:
    """Evaluate every (chunk_size, min_similarity) combination."""
    results: list[ConfigResult] = []
    for size in chunk_sizes:
        for gate in min_similarities:
            results.append(
                evaluate_config(embedder, chunk_size=size, min_similarity=gate, hybrid=hybrid)
            )
    return results


def best_config(results: list[ConfigResult]) -> ConfigResult | None:
    """Passing config closest to PRD defaults (1000 chars, 0.35), else None."""
    passing = [r for r in results if r.passes]
    if not passing:
        return None
    return min(
        passing,
        key=lambda r: (
            abs(r.chunk_size - 1000),
            abs(r.min_similarity - 0.35),
        ),
    )


def format_report(
    results: list[ConfigResult],
    *,
    mode: str,
    embedder_label: str,
    chosen: ConfigResult | None,
    hybrid: bool = False,
) -> str:
    """Human-readable report (stdout + optional JSON companion)."""
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append("ParhoAI retrieval eval - PRD 18.2 / V10")
    lines.append("=" * 72)
    lines.append(f"embedder mode : {mode} ({embedder_label})")
    lines.append(f"BM25 hybrid   : {'on (M10 fusion measured)' if hybrid else 'off'}")
    lines.append(
        f"fixture       : {len(FIXTURE_PAGES)} pages, {len(QA_PAIRS)} Q/A pairs, "
        f"{len(OUT_OF_DOC_QUESTIONS)} out-of-doc questions"
    )
    lines.append(
        f"targets       : recall@5 >= {TARGET_RECALL_AT_5}, "
        f"out-of-doc below gate >= {TARGET_OUT_OF_DOC_BELOW}"
    )
    lines.append("")
    header = (
        f"{'chunk_size':>11} {'min_sim':>8} {'chunks':>7} {'recall@5':>9} {'out<gate':>9}  pass"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for r in sorted(results, key=lambda r: (r.chunk_size, r.min_similarity)):
        mark = "YES" if r.passes else "no"
        lines.append(
            f"{r.chunk_size:>11} {r.min_similarity:>8.2f} {r.n_chunks:>7} "
            f"{r.recall_at_5:>9.2f} {r.out_of_doc_below:>9.2f}  {mark}"
        )
    lines.append("")
    if chosen is None:
        lines.append("RESULT: FAIL - no configuration met both PRD targets.")
        lines.append("See per-config 'misses' in the JSON output for diagnosis.")
    else:
        lines.append(
            f"RESULT: PASS - best config chunk_size={chosen.chunk_size}, "
            f"MIN_SIMILARITY={chosen.min_similarity}"
        )
        lines.append(
            f"  recall@5 = {chosen.recall_at_5:.2f} "
            f"({chosen.hits}/{len(QA_PAIRS)}), "
            f"out-of-doc below gate = {chosen.out_of_doc_below:.2f} "
            f"({chosen.out_below}/{len(OUT_OF_DOC_QUESTIONS)})"
        )
        if chosen.chunk_size != 1000 or chosen.min_similarity != 0.35:
            lines.append(
                "  NOTE: differs from current defaults (1000 / 0.35) - update "
                "core/config.py only after a --mode real run confirms."
            )
        if mode != "real":
            lines.append(
                "  NOTE: offline mode measures lexical overlap, not semantics. "
                "Re-run with --mode real (GOOGLE_API_KEY) before recording V10."
            )
    return "\n".join(lines)


def results_to_json(
    results: list[ConfigResult],
    *,
    mode: str,
    embedder_label: str,
    chosen: ConfigResult | None,
    hybrid: bool = False,
) -> dict[str, Any]:
    return {
        "mode": mode,
        "embedder": embedder_label,
        "hybrid": hybrid,
        "targets": {
            "recall_at_5": TARGET_RECALL_AT_5,
            "out_of_doc_below": TARGET_OUT_OF_DOC_BELOW,
            "top_k": TOP_K,
        },
        "fixture": {
            "pages": len(FIXTURE_PAGES),
            "qa_pairs": len(QA_PAIRS),
            "out_of_doc_questions": len(OUT_OF_DOC_QUESTIONS),
        },
        "chosen": None
        if chosen is None
        else {
            "chunk_size": chosen.chunk_size,
            "min_similarity": chosen.min_similarity,
            "recall_at_5": chosen.recall_at_5,
            "out_of_doc_below": chosen.out_of_doc_below,
        },
        "results": [
            {
                "chunk_size": r.chunk_size,
                "min_similarity": r.min_similarity,
                "n_chunks": r.n_chunks,
                "recall_at_5": r.recall_at_5,
                "out_of_doc_below": r.out_of_doc_below,
                "passes": r.passes,
                "misses": r.details.get("misses", []),
                "out_of_doc_max": r.details.get("out_of_doc_max"),
            }
            for r in results
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ParhoAI retrieval-quality eval (V10)")
    parser.add_argument(
        "--mode",
        choices=("auto", "real", "offline"),
        default="auto",
        help="embedder: real=production API, offline=deterministic local, auto=key?real:offline",
    )
    parser.add_argument(
        "--chunk-sizes",
        type=int,
        nargs="+",
        default=DEFAULT_CHUNK_SIZES,
        help="CHUNK_SIZE values to sweep",
    )
    parser.add_argument(
        "--min-similarities",
        type=float,
        nargs="+",
        default=DEFAULT_MIN_SIMILARITIES,
        help="MIN_SIMILARITY gates to sweep",
    )
    parser.add_argument("--json", type=Path, default=None, help="write results JSON to this path")
    parser.add_argument(
        "--hybrid",
        action="store_true",
        help="measure M10 BM25+cosine fusion on the recall target (PRD §13.4)",
    )
    args = parser.parse_args(argv)

    embedder, label = resolve_embedder(args.mode)
    results = run_sweep(
        embedder,
        chunk_sizes=args.chunk_sizes,
        min_similarities=args.min_similarities,
        hybrid=args.hybrid,
    )
    chosen = best_config(results)
    report = format_report(
        results, mode=args.mode, embedder_label=label, chosen=chosen, hybrid=args.hybrid
    )
    print(report)

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        payload = results_to_json(
            results, mode=args.mode, embedder_label=label, chosen=chosen, hybrid=args.hybrid
        )
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nJSON written to {args.json}")

    return 0 if chosen is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
