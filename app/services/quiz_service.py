"""Quiz service: grounded generation, validation, scoring, history (PRD §8.5).

JSON contract (§10.5) validated with Pydantic; invalid items dropped and
regenerated once; <70% valid after retry → error (FR-QUIZ-3). Correct option
positions are shuffled server-side (FR-QUIZ-8); scoring is pure Python (FR-QUIZ-5).

NFR-7 split: the Pydantic contract + shuffling live in
:mod:`app.services.quiz_validation` and attempt scoring/history in
:mod:`app.services.quiz_attempts`. This module keeps ``generate``, which owns
the ``get_llm`` provider-factory call the test suite monkeypatches.
"""

from __future__ import annotations

import random
import uuid

from app.ai.factory import get_llm
from app.ai.prompts import quiz as quiz_prompts
from app.core.errors import (
    NotFoundError,
    QuizGenerationError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.types import Difficulty, Style
from app.db.engine import session_scope
from app.db.models import Quiz, QuizQuestion
from app.db.repositories import quiz as quiz_repo
from app.services import rate_limit_service
from app.services.document_service import require_ready
from app.services.quiz_attempts import (
    AttemptResult,
    attempt_detail,
    get_questions,
    get_quiz,
    history,
    history_rows,
    stats,
    submit,
    topic_breakdown,
)
from app.services.quiz_validation import (
    QuestionIn,
    QuizPayload,
    shuffle_question,
    validate_quiz_json,
)
from app.services.summary_service import _document_pages, _page_labelled_text

log = get_logger(__name__)

__all__ = [
    "EXTRA_QUESTIONS",
    "MIN_VALID_RATIO",
    "QUIZ_CONTEXT_CHARS",
    "AttemptResult",
    "QuestionIn",
    "QuizPayload",
    "attempt_detail",
    "generate",
    "get_questions",
    "get_quiz",
    "history",
    "history_rows",
    "shuffle_question",
    "stats",
    "submit",
    "topic_breakdown",
    "validate_quiz_json",
]

#: Context sampling budget per quiz call (PRD §13.8).
QUIZ_CONTEXT_CHARS = 15_000
#: Generate n+2, keep first n valid (PRD §13.8).
EXTRA_QUESTIONS = 2
#: Minimum valid ratio after one retry (FR-QUIZ-3).
MIN_VALID_RATIO = 0.7


# --------------------------------------------------------------------------- #
# Generation (FR-QUIZ-1..4)
# --------------------------------------------------------------------------- #
def generate(
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    n: int = 10,
    difficulty: Difficulty = Difficulty.MIXED,
    topic_id: uuid.UUID | None = None,
    style: Style | None = None,
) -> Quiz:
    """Generate a grounded quiz with validated, shuffled questions."""
    if n not in (5, 10, 15):
        raise ValidationError("Number of questions must be 5, 10 or 15.")
    style = style or Style(language="english")
    require_ready(user_id, document_id)

    # Verify topic belongs to this document (ownership).
    topic_name: str | None = None
    if topic_id is not None:
        with session_scope() as session:
            topic = quiz_repo.get_topic(session, topic_id)
            if topic is None or topic.document_id != document_id:
                raise NotFoundError()
            topic_name = topic.name

    rate_limit_service.check_ai_quota(user_id)
    pages = _document_pages(user_id, document_id)
    valid_pages = {p for p, _ in pages}

    # Context: stratified sample across pages (§13.8) or top chunks for a topic.
    if topic_name:
        context_block = _topic_context(document_id, topic_name, pages)
    else:
        context_block = _stratified_context(pages, QUIZ_CONTEXT_CHARS)

    llm = get_llm()
    system = quiz_prompts.build_system_prompt(n + EXTRA_QUESTIONS, difficulty, style.language)

    def _attempt(raw_prompt: str) -> list[QuestionIn]:
        with rate_limit_service.timed_usage(user_id, "quiz", llm.name) as usage:
            result = llm.generate(
                system=system,
                prompt=raw_prompt,
                temperature=0.3,
                max_output_tokens=3000,
                json_mode=True,
            )
            usage.record_tokens(result.input_tokens, result.output_tokens)
        return validate_quiz_json(result.text, valid_pages)

    questions = _attempt(quiz_prompts.build_user_prompt(context_block, topic_name))

    # FR-QUIZ-3: invalid → one repair retry; still <70% valid → error.
    if len(questions) < n:
        repaired = _attempt(quiz_prompts.build_user_prompt(context_block, topic_name))
        # Merge with first attempt, de-duplicating by question text.
        seen = {" ".join(q.question.lower().split()) for q in questions}
        for q in repaired:
            key = " ".join(q.question.lower().split())
            if key not in seen:
                questions.append(q)
                seen.add(key)

    if len(questions) < n:
        ratio = len(questions) / n
        if ratio < MIN_VALID_RATIO:
            log.warning("quiz generation produced only %d/%d valid questions", len(questions), n)
            raise QuizGenerationError()
        # Between 70% and 100%: accept what we have (still a usable quiz).

    keep = questions[:n]

    # Persist quiz + shuffled questions.
    rng = random.Random()
    with session_scope() as session:
        quiz = Quiz(
            user_id=user_id,
            document_id=document_id,
            difficulty=difficulty.value,
            language=style.language,
            topic_id=topic_id,
        )
        quiz_repo.create_quiz(session, quiz)
        rows: list[QuizQuestion] = []
        for position, q in enumerate(keep, start=1):
            options, correct = shuffle_question(q, rng)
            topic_label = q.topic.strip()[:150] if q.topic.strip() else None
            rows.append(
                QuizQuestion(
                    quiz_id=quiz.id,
                    position=position,
                    question=q.question.strip(),
                    options=options,
                    correct_index=correct,
                    explanation=q.explanation.strip(),
                    pages=q.pages,
                    topic_label=topic_label,
                    difficulty=q.difficulty,
                )
            )
        quiz_repo.add_questions(session, rows)
        return quiz


def _stratified_context(pages: list[tuple[int, str]], budget: int) -> str:
    """Sample chunks evenly across pages so every section can be tested (§13.8)."""
    if not pages:
        return ""
    per_page = max(300, budget // max(1, len(pages)))
    parts = []
    total = 0
    for page, text in pages:
        block = f"[p.{page}] {text[:per_page]}"
        if total + len(block) > budget:
            break
        parts.append(block)
        total += len(block)
    return "\n\n".join(parts) if parts else _page_labelled_text(pages, max_chars=budget)


def _topic_context(document_id: uuid.UUID, topic_name: str, pages: list[tuple[int, str]]) -> str:
    """Retrieve top chunks for the topic query (PRD §13.8)."""
    try:
        from app.ai.factory import get_embedder
        from app.ai.rag.retriever import retrieve

        embedder = get_embedder()
        vec = embedder.embed_query(topic_name)
        chunks = retrieve(document_id, vec, top_k=8, min_similarity=0.0, query_text=topic_name)
        if chunks:
            return "\n\n".join(f"[p.{c.page_start}] {c.text}" for c in chunks)
    except Exception:  # noqa: BLE001 - fall back to stratified sampling
        log.info("topic retrieval failed; using stratified context")
    return _stratified_context(pages, QUIZ_CONTEXT_CHARS)
