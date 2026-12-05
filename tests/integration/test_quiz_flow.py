"""Integration: quiz generation → attempt → score → history (AC-QUIZ-1..3).

Fake LLM returns a valid quiz JSON; scoring and persistence use the real DB.
"""

from __future__ import annotations

import json
import uuid

import pytest

from app.ai.factory import reset_provider_cache
from app.core.errors import NotFoundError, ValidationError
from app.core.types import Difficulty
from app.services import document_service, quiz_service
from tests.conftest import FakeEmbedder, FakeLLM
from tests.fixtures import pdf_factory

QUIZ_JSON = json.dumps(
    {
        "questions": [
            {
                "question": f"Question {i} about topic {i % 3}?",
                "options": [f"opt{i}a", f"opt{i}b", f"opt{i}c", f"opt{i}d"],
                "correct_index": i % 4,
                "explanation": "Because the document says so.",
                "pages": [1],
                "topic": f"Topic {i % 3}",
                "difficulty": ["easy", "medium", "hard"][i % 3],
            }
            for i in range(12)
        ]
    }
)


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    """Fake LLM that always returns a valid 12-question quiz JSON."""
    llm = FakeLLM(reply=QUIZ_JSON)
    embedder = FakeEmbedder()
    monkeypatch.setattr("app.services.quiz_service.get_llm", lambda: llm)
    # quiz_service imports get_embedder lazily from the factory — patch there.
    monkeypatch.setattr("app.ai.factory.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.document_service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.summary_service.get_llm", lambda: llm)
    reset_provider_cache()
    yield llm, embedder
    reset_provider_cache()


@pytest.fixture()
def user_id() -> uuid.UUID:
    from app.services import auth_service

    return auth_service.register(f"q{uuid.uuid4().hex[:8]}@test.com", "Study2026").id


@pytest.fixture()
def ready_doc(user_id: uuid.UUID) -> uuid.UUID:
    doc = document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert doc.status == "ready"
    return doc.id


# --------------------------------------------------------------------------- #
# AC-QUIZ-1: structure of a generated quiz
# --------------------------------------------------------------------------- #
def test_generate_quiz_structure(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    quiz = quiz_service.generate(user_id, ready_doc, n=10, difficulty=Difficulty.MIXED)
    questions = quiz_service.get_questions(user_id, quiz.id)
    assert len(questions) == 10
    for q in questions:
        assert len(q.options) == 4
        assert len({o.lower() for o in q.options}) == 4
        assert 0 <= q.correct_index <= 3
        assert q.explanation
        assert isinstance(q.pages, list) and q.pages
        assert q.difficulty in ("easy", "medium", "hard")


def test_generate_rejects_invalid_count(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    with pytest.raises(ValidationError):
        quiz_service.generate(user_id, ready_doc, n=7)


def test_generate_requires_owned_document(user_id: uuid.UUID) -> None:
    from app.services import auth_service

    other = auth_service.register(f"z{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    doc = document_service.ingest_pdf(other.id, "t.pdf", pdf_factory.one_page_pdf("body " * 50))
    with pytest.raises(NotFoundError):
        quiz_service.generate(user_id, doc.id, n=5)


# --------------------------------------------------------------------------- #
# AC-QUIZ-2/3: scoring & persistence
# --------------------------------------------------------------------------- #
def test_submit_scores_and_persists(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    quiz = quiz_service.generate(user_id, ready_doc, n=5)
    questions = quiz_service.get_questions(user_id, quiz.id)

    # Answer: first two correct, one wrong, two unanswered.
    answers: dict[str, int | None] = {}
    answers[str(questions[0].id)] = questions[0].correct_index
    answers[str(questions[1].id)] = questions[1].correct_index
    wrong = (questions[2].correct_index + 1) % 4
    answers[str(questions[2].id)] = wrong
    # questions 3, 4 left unanswered (None)

    result = quiz_service.submit(user_id, quiz.id, answers)
    assert result.score == 2
    assert result.total == 5
    assert result.percent == 40.0

    # Persisted and visible in history (AC-QUIZ-3).
    attempts = quiz_service.history(user_id, ready_doc)
    assert len(attempts) == 1
    assert attempts[0].score == 2

    detail = quiz_service.attempt_detail(user_id, attempts[0].id)
    assert len(detail.answers) == 5
    unanswered = [a for a in detail.answers if a.selected_index is None]
    assert len(unanswered) == 2
    assert all(not a.is_correct for a in unanswered)


def test_all_correct_scores_full(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    quiz = quiz_service.generate(user_id, ready_doc, n=5)
    questions = quiz_service.get_questions(user_id, quiz.id)
    answers = {str(q.id): q.correct_index for q in questions}
    result = quiz_service.submit(user_id, quiz.id, answers)
    assert result.score == 5
    assert result.percent == 100.0


def test_submit_tolerates_malformed_answer_values(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    """Non-numeric / out-of-range answers score as unanswered — never raise.

    Regression (found by mypy during the M9 hardening pass): when ``int(raw)``
    raised, ``selected`` became ``None`` and the bounds check then evaluated
    ``None < 0`` → TypeError, crashing the whole submission.
    """
    quiz = quiz_service.generate(user_id, ready_doc, n=5)
    questions = quiz_service.get_questions(user_id, quiz.id)
    answers: dict[str, int | None] = {}
    answers[str(questions[0].id)] = "not-a-number"  # type: ignore[dict-item]
    answers[str(questions[1].id)] = 99  # out of range → treated as unanswered

    result = quiz_service.submit(user_id, quiz.id, answers)
    assert result.total == 5
    assert result.score == 0
    assert result.percent == 0.0
    # Malformed values persisted as unanswered, not as a bogus selection.
    detail = quiz_service.attempt_detail(user_id, result.attempt.id)
    by_q = {a.question_id: a for a in detail.answers}
    assert by_q[questions[0].id].selected_index is None
    assert by_q[questions[1].id].selected_index is None


def test_topic_breakdown(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    # PRD §10.5 allows only 5, 10 or 15 questions per quiz.
    quiz = quiz_service.generate(user_id, ready_doc, n=5)
    questions = quiz_service.get_questions(user_id, quiz.id)
    answers = {str(q.id): q.correct_index for q in questions}
    result = quiz_service.submit(user_id, quiz.id, answers)
    breakdown = quiz_service.topic_breakdown(result)
    assert breakdown
    assert sum(total for _, total in breakdown.values()) == 5
    assert all(correct == total for correct, total in breakdown.values())  # all correct


def test_foreign_attempt_detail_not_found(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    from app.services import auth_service

    other = auth_service.register(f"w{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    their_doc = document_service.ingest_pdf(
        other.id, "their.pdf", pdf_factory.one_page_pdf("their notes " * 40)
    )
    quiz = quiz_service.generate(other.id, their_doc.id, n=5)
    result = quiz_service.submit(other.id, quiz.id, {})
    with pytest.raises(NotFoundError):
        quiz_service.attempt_detail(user_id, result.attempt.id)


def test_invalid_quiz_json_raises_generation_error(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    """FR-QUIZ-3: <70% valid after retry → clear error, no partial quiz."""
    llm, _ = fake_ai
    llm.reply = "this is not json"
    with pytest.raises(Exception) as exc:
        quiz_service.generate(user_id, ready_doc, n=10)
    assert "quiz" in str(exc.value).lower() or "try again" in str(exc.value).lower()
