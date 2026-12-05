"""Quiz service: grounded generation, validation, scoring, history (PRD §8.5).

JSON contract (§10.5) validated with Pydantic; invalid items dropped and
regenerated once; <70% valid after retry → error (FR-QUIZ-3). Correct option
positions are shuffled server-side (FR-QUIZ-8); scoring is pure Python (FR-QUIZ-5).
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import UTC, datetime

from pydantic import BaseModel, Field, field_validator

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
from app.db.models import AttemptAnswer, Quiz, QuizAttempt, QuizQuestion
from app.db.repositories import documents as docs_repo
from app.db.repositories import quiz as quiz_repo
from app.services import rate_limit_service
from app.services.document_service import require_ready
from app.services.summary_service import _document_pages, _page_labelled_text

log = get_logger(__name__)

#: Context sampling budget per quiz call (PRD §13.8).
QUIZ_CONTEXT_CHARS = 15_000
#: Generate n+2, keep first n valid (PRD §13.8).
EXTRA_QUESTIONS = 2
#: Minimum valid ratio after one retry (FR-QUIZ-3).
MIN_VALID_RATIO = 0.7


# --------------------------------------------------------------------------- #
# Pydantic contract (PRD §10.5)
# --------------------------------------------------------------------------- #
class QuestionIn(BaseModel):
    """One LLM-produced question before shuffling."""

    question: str = Field(min_length=1)
    options: list[str]
    correct_index: int = Field(ge=0, le=3)
    explanation: str = Field(min_length=1)
    pages: list[int] = Field(min_length=1)
    topic: str = ""
    difficulty: str = "medium"

    @field_validator("options")
    @classmethod
    def _four_distinct(cls, v: list[str]) -> list[str]:
        if len(v) != 4:
            raise ValueError("exactly 4 options required")
        cleaned = [o.strip() for o in v]
        if any(not o for o in cleaned):
            raise ValueError("options must be non-empty")
        if len({o.lower() for o in cleaned}) != 4:
            raise ValueError("options must be distinct")
        return cleaned

    @field_validator("difficulty")
    @classmethod
    def _difficulty(cls, v: str) -> str:
        v = v.lower().strip()
        if v not in ("easy", "medium", "hard"):
            raise ValueError("difficulty must be easy|medium|hard")
        return v


class QuizPayload(BaseModel):
    """Envelope for the LLM's JSON output."""

    questions: list[QuestionIn]


def validate_quiz_json(raw: str, valid_pages: set[int]) -> list[QuestionIn]:
    """Parse + validate LLM output; drop invalid items (FR-QUIZ-3).

    Returns:
        Valid questions whose pages exist in the document.
    """
    try:
        data = json.loads(raw)
        payload = QuizPayload.model_validate(data)
    except Exception as exc:  # noqa: BLE001 - any JSON/schema failure
        log.warning("quiz JSON invalid: %s", type(exc).__name__)
        return []

    seen: set[str] = set()
    valid: list[QuestionIn] = []
    for q in payload.questions:
        key = " ".join(q.question.lower().split())
        if key in seen:
            continue
        # Every cited page must exist in the document.
        pages = [p for p in q.pages if p in valid_pages]
        if not pages:
            continue
        q.pages = sorted(set(pages))
        seen.add(key)
        valid.append(q)
    return valid


def shuffle_question(q: QuestionIn, rng: random.Random | None = None) -> tuple[list[str], int]:
    """Shuffle options server-side, preserving the correct answer (FR-QUIZ-8)."""
    rng = rng or random.Random()
    correct_text = q.options[q.correct_index]
    order = list(range(4))
    rng.shuffle(order)
    new_options = [q.options[i] for i in order]
    new_correct = new_options.index(correct_text)
    return new_options, new_correct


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


# --------------------------------------------------------------------------- #
# Attempts & scoring (FR-QUIZ-5..7)
# --------------------------------------------------------------------------- #
class AttemptResult:
    """Scored attempt returned to the UI."""

    def __init__(
        self, attempt: QuizAttempt, answers: list[AttemptAnswer], questions: list[QuizQuestion]
    ) -> None:
        self.attempt = attempt
        self.answers = answers
        self.questions = questions

    @property
    def score(self) -> int:
        return self.attempt.score

    @property
    def total(self) -> int:
        return self.attempt.total

    @property
    def percent(self) -> float:
        return (self.attempt.score / self.attempt.total * 100) if self.attempt.total else 0.0


def get_quiz(user_id: uuid.UUID, quiz_id: uuid.UUID) -> Quiz:
    """Fetch a quiz after ownership verification (SEC-6)."""
    with session_scope() as session:
        quiz = quiz_repo.get_quiz(session, user_id, quiz_id)
        if quiz is None:
            raise NotFoundError()
        return quiz


def get_questions(user_id: uuid.UUID, quiz_id: uuid.UUID) -> list[QuizQuestion]:
    """Questions of an owned quiz in position order."""
    get_quiz(user_id, quiz_id)
    with session_scope() as session:
        return quiz_repo.get_questions(session, quiz_id)


def submit(
    user_id: uuid.UUID,
    quiz_id: uuid.UUID,
    answers: dict[str, int | None],
    started_at: datetime | None = None,
) -> AttemptResult:
    """Score and persist an attempt (server-side, no LLM — FR-QUIZ-5).

    Args:
        answers: mapping question_id (str) → selected option index or None.
    """
    quiz = get_quiz(user_id, quiz_id)
    with session_scope() as session:
        questions = quiz_repo.get_questions(session, quiz_id)
        if not questions:
            raise ValidationError("This quiz has no questions.")

        # Score first (pure Python, no LLM — FR-QUIZ-5).
        score = 0
        graded: list[tuple[uuid.UUID, int | None, bool]] = []
        for q in questions:
            raw = answers.get(str(q.id))
            selected: int | None
            if raw is None:
                selected = None
            else:
                try:
                    parsed: int | None = int(raw)
                except (TypeError, ValueError):
                    parsed = None
                # `parsed is not None` must come first: a malformed answer
                # previously fell through to `None < 0` → TypeError (mypy find).
                selected = parsed if parsed is not None and 0 <= parsed <= 3 else None
            correct = selected is not None and selected == q.correct_index
            if correct:
                score += 1  # unanswered counts as incorrect (AC-QUIZ-2)
            graded.append((q.id, selected, correct))

        now = datetime.now(UTC)
        attempt = quiz_repo.create_attempt(
            session,
            quiz_id=quiz.id,
            user_id=user_id,
            score=score,
            total=len(questions),
            started_at=started_at or now,
            submitted_at=now,
        )
        answer_rows = [
            AttemptAnswer(
                attempt_id=attempt.id,
                question_id=qid,
                selected_index=selected,
                is_correct=correct,
            )
            for qid, selected, correct in graded
        ]
        quiz_repo.add_answers(session, answer_rows)
        _recompute_progress(session, user_id, quiz.document_id)
        return AttemptResult(attempt, answer_rows, questions)


def _recompute_progress(session, user_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Materialise topic mastery after each attempt (PRD §10.7 formula).

    mastery = Σ(correct_i · w_i) / Σ w_i over the last 3 attempts' answers on
    that topic; weights easy=1, medium=1.5, hard=2. Requires ≥3 answered
    questions on the topic, else no row is written ("Not enough data").
    """
    from app.db.repositories import progress as progress_repo

    topics = quiz_repo.list_topics(session, document_id)
    if not topics:
        return
    topic_by_id = {t.id: t for t in topics}
    attempts = quiz_repo.recent_attempts_for_topics(session, user_id, list(topic_by_id), limit=3)

    # Collect (topic_id, correct, difficulty) over the last 3 attempts.
    per_topic: dict[uuid.UUID, list[tuple[bool, str]]] = {t.id: [] for t in topics}
    for attempt in attempts:
        for ans in quiz_repo.get_answers(session, attempt.id):
            question = quiz_repo.get_question(session, ans.question_id)
            if question is None or question.topic_id is None:
                continue
            if question.topic_id in per_topic:
                per_topic[question.topic_id].append((ans.is_correct, question.difficulty))

    weights = {"easy": 1.0, "medium": 1.5, "hard": 2.0}
    for topic_id, results in per_topic.items():
        if len(results) < 3:
            continue  # not enough data (§10.7)
        num = sum((1.0 if ok else 0.0) * weights.get(diff, 1.5) for ok, diff in results)
        den = sum(weights.get(diff, 1.5) for _, diff in results)
        mastery = num / den if den else 0.0
        progress_repo.upsert(session, user_id, topic_id, mastery, len(results))


def history(user_id: uuid.UUID, document_id: uuid.UUID | None = None) -> list[QuizAttempt]:
    """Attempt history for the user (optionally one document)."""
    with session_scope() as session:
        return quiz_repo.list_attempts(session, user_id, document_id)


def stats(user_id: uuid.UUID) -> tuple[int, float | None]:
    """(attempt count, average score %) for the Dashboard/Settings metrics."""
    with session_scope() as session:
        return (
            quiz_repo.count_attempts(session, user_id),
            quiz_repo.average_score(session, user_id),
        )


def history_rows(user_id: uuid.UUID) -> list[tuple[QuizAttempt, str | None]]:
    """Recent attempts paired with the source document's filename (FR-QUIZ-7).

    One query round instead of two repo calls per row from the page layer.
    """
    with session_scope() as session:
        attempts = quiz_repo.list_attempts(session, user_id)
        rows: list[tuple[QuizAttempt, str | None]] = []
        for attempt in attempts:
            quiz = quiz_repo.get_quiz(session, user_id, attempt.quiz_id)
            doc = (
                docs_repo.get_by_id(session, user_id, quiz.document_id)
                if quiz is not None
                else None
            )
            rows.append((attempt, doc.filename if doc is not None else None))
        return rows


def attempt_detail(user_id: uuid.UUID, attempt_id: uuid.UUID) -> AttemptResult:
    """Load a persisted attempt with its answers and questions (review screen)."""
    with session_scope() as session:
        attempt = quiz_repo.get_attempt(session, user_id, attempt_id)
        if attempt is None:
            raise NotFoundError()
        answers = quiz_repo.get_answers(session, attempt.id)
        questions = quiz_repo.get_questions(session, attempt.quiz_id)
        return AttemptResult(attempt, answers, questions)


def topic_breakdown(result: AttemptResult) -> dict[str, tuple[int, int]]:
    """Per-topic (correct, total) breakdown for the results screen (FR-QUIZ-6)."""
    answer_by_q = {a.question_id: a for a in result.answers}
    counts: dict[str, list[int]] = {}
    for q in result.questions:
        label = q.topic_label or "General"
        counts.setdefault(label, [0, 0])
        counts[label][1] += 1
        ans = answer_by_q.get(q.id)
        if ans is not None and ans.is_correct:
            counts[label][0] += 1
    return {label: (correct, total) for label, (correct, total) in counts.items()}
