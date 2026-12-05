"""Quiz, question, attempt and summary/topic repositories (PRD §8.5, §14).

Ownership: quiz reads require ``user_id``; child rows (questions, answers) are
accessed only after the parent quiz/attempt ownership check in the same call.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AttemptAnswer,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    Summary,
    Topic,
)


# --------------------------------------------------------------------------- #
# Quizzes & questions
# --------------------------------------------------------------------------- #
def create_quiz(session: Session, quiz: Quiz) -> Quiz:
    """Insert a generated quiz header row."""
    session.add(quiz)
    session.flush()
    return quiz


def get_quiz(session: Session, user_id: uuid.UUID, quiz_id: uuid.UUID) -> Quiz | None:
    """Fetch a quiz owned by ``user_id`` (None → NotFound upstream)."""
    return session.scalar(select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user_id))


def add_questions(session: Session, questions: list[QuizQuestion]) -> None:
    """Bulk-insert validated questions."""
    session.add_all(questions)
    session.flush()


def get_questions(session: Session, quiz_id: uuid.UUID) -> list[QuizQuestion]:
    """Questions of a quiz in position order."""
    return list(
        session.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.quiz_id == quiz_id)
            .order_by(QuizQuestion.position)
        ).all()
    )


def get_question(session: Session, question_id: uuid.UUID) -> QuizQuestion | None:
    """Fetch a single question by id."""
    return session.get(QuizQuestion, question_id)


# --------------------------------------------------------------------------- #
# Attempts
# --------------------------------------------------------------------------- #
def create_attempt(
    session: Session,
    *,
    quiz_id: uuid.UUID,
    user_id: uuid.UUID,
    score: int,
    total: int,
    started_at: datetime,
    submitted_at: datetime,
) -> QuizAttempt:
    """Persist a submitted attempt (AC-QUIZ-3)."""
    attempt = QuizAttempt(
        quiz_id=quiz_id,
        user_id=user_id,
        score=score,
        total=total,
        started_at=started_at,
        submitted_at=submitted_at,
    )
    session.add(attempt)
    session.flush()
    return attempt


def add_answers(session: Session, answers: list[AttemptAnswer]) -> None:
    """Persist per-question selections (PRD FR-QUIZ-5)."""
    session.add_all(answers)
    session.flush()


def get_attempt(session: Session, user_id: uuid.UUID, attempt_id: uuid.UUID) -> QuizAttempt | None:
    """Fetch an attempt owned by ``user_id``."""
    return session.scalar(
        select(QuizAttempt).where(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user_id)
    )


def get_answers(session: Session, attempt_id: uuid.UUID) -> list[AttemptAnswer]:
    """All answers of one attempt."""
    return list(
        session.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_id)).all()
    )


def list_attempts(
    session: Session, user_id: uuid.UUID, document_id: uuid.UUID | None = None, limit: int = 50
) -> list[QuizAttempt]:
    """Attempt history for a user (optionally one document), newest first."""
    stmt = select(QuizAttempt).where(QuizAttempt.user_id == user_id)
    if document_id is not None:
        stmt = stmt.join(Quiz).where(Quiz.document_id == document_id)
    stmt = stmt.order_by(QuizAttempt.submitted_at.desc()).limit(limit)
    return list(session.scalars(stmt).all())


def recent_attempts_for_topics(
    session: Session, user_id: uuid.UUID, topic_ids: list[uuid.UUID], limit: int = 3
) -> list[QuizAttempt]:
    """Last N attempts that used quizzes tagged with any of ``topic_ids``.

    Used by the mastery formula (PRD §10.7: last 3 attempts per topic).
    """
    if not topic_ids:
        return []
    stmt = (
        select(QuizAttempt)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
        .join(QuizQuestion, QuizQuestion.quiz_id == Quiz.id)
        .where(
            QuizAttempt.user_id == user_id,
            QuizQuestion.topic_id.in_(topic_ids),
        )
        .order_by(QuizAttempt.submitted_at.desc())
        .distinct()
        .limit(limit)
    )
    return list(session.scalars(stmt).all())


# --------------------------------------------------------------------------- #
# Topics
# --------------------------------------------------------------------------- #
def replace_topics(session: Session, document_id: uuid.UUID, topics: list[Topic]) -> None:
    """Replace the cached topic list for a document (generated once, §8.7)."""
    session.execute(delete(Topic).where(Topic.document_id == document_id))
    session.add_all(topics)
    session.flush()


def list_topics(session: Session, document_id: uuid.UUID) -> list[Topic]:
    """Topics of a document ordered by importance then pages."""
    return list(
        session.scalars(
            select(Topic)
            .where(Topic.document_id == document_id)
            .order_by(Topic.importance.desc(), Topic.page_start)
        ).all()
    )


def get_topic(session: Session, topic_id: uuid.UUID) -> Topic | None:
    """Fetch a topic by id (ownership verified via document in services)."""
    return session.get(Topic, topic_id)


# --------------------------------------------------------------------------- #
# Summary cache (FR-SUM-5)
# --------------------------------------------------------------------------- #
def get_summary(
    session: Session, document_id: uuid.UUID, mode: str, length: str, language: str
) -> Summary | None:
    """Cache lookup by (document, mode, length, language)."""
    return session.scalar(
        select(Summary).where(
            Summary.document_id == document_id,
            Summary.mode == mode,
            Summary.length == length,
            Summary.language == language,
        )
    )


def save_summary(session: Session, summary: Summary) -> Summary:
    """Insert/refresh a cached summary."""
    session.add(summary)
    session.flush()
    return summary


def delete_summary(
    session: Session, document_id: uuid.UUID, mode: str, length: str, language: str
) -> None:
    """Invalidate one cache entry (Regenerate button bypasses cache)."""
    session.execute(
        delete(Summary).where(
            Summary.document_id == document_id,
            Summary.mode == mode,
            Summary.length == length,
            Summary.language == language,
        )
    )
    session.flush()


def count_quizzes(session: Session, user_id: uuid.UUID) -> int:
    """Total quizzes generated (dashboard metric)."""
    return (
        session.scalar(select(func.count()).select_from(Quiz).where(Quiz.user_id == user_id)) or 0
    )


def count_attempts(session: Session, user_id: uuid.UUID) -> int:
    """Total attempts submitted (dashboard metric)."""
    return (
        session.scalar(
            select(func.count()).select_from(QuizAttempt).where(QuizAttempt.user_id == user_id)
        )
        or 0
    )


def average_score(session: Session, user_id: uuid.UUID) -> float | None:
    """Mean percentage across attempts (dashboard metric)."""
    row = session.execute(
        select(func.avg(QuizAttempt.score * 100.0 / QuizAttempt.total)).where(
            QuizAttempt.user_id == user_id
        )
    ).one_or_none()
    return float(row[0]) if row and row[0] is not None else None
