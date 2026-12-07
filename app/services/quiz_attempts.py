"""Attempt scoring, history and mastery recomputation (FR-QUIZ-5..7, §10.7).

Split from :mod:`app.services.quiz_service` for the NFR-7 module-size guideline.
Scoring is pure Python, server-side — no LLM call happens here (FR-QUIZ-5).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.errors import NotFoundError, ValidationError
from app.db.engine import session_scope
from app.db.models import AttemptAnswer, Quiz, QuizAttempt, QuizQuestion
from app.db.repositories import documents as docs_repo
from app.db.repositories import quiz as quiz_repo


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
