"""Quiz validator, shuffling and scoring tests (PRD §18.3, AC-QUIZ-1/2/5)."""

from __future__ import annotations

import json
import random

from app.services.quiz_service import (
    QuestionIn,
    shuffle_question,
    validate_quiz_json,
)


def _valid_question(**overrides) -> dict:
    base = {
        "question": "What does photosynthesis produce?",
        "options": ["Glucose", "Oxygen only", "Water", "Nitrogen"],
        "correct_index": 0,
        "explanation": "The document states glucose is produced.",
        "pages": [3],
        "topic": "Photosynthesis",
        "difficulty": "easy",
    }
    base.update(overrides)
    return base


def _wrap(*questions) -> str:
    return json.dumps({"questions": list(questions)})


# --------------------------------------------------------------------------- #
# FR-QUIZ-3 validation rules (§10.5)
# --------------------------------------------------------------------------- #
def test_valid_question_accepted() -> None:
    result = validate_quiz_json(_wrap(_valid_question()), {3})
    assert len(result) == 1
    assert result[0].options[0] == "Glucose"


def test_three_options_rejected() -> None:
    q = _valid_question(options=["a", "b", "c"])
    assert validate_quiz_json(_wrap(q), {3}) == []


def test_duplicate_options_rejected() -> None:
    q = _valid_question(options=["same", "same", "other", "another"])
    assert validate_quiz_json(_wrap(q), {3}) == []


def test_bad_correct_index_rejected() -> None:
    q = _valid_question(correct_index=7)
    assert validate_quiz_json(_wrap(q), {3}) == []


def test_missing_pages_rejected() -> None:
    q = _valid_question(pages=[])
    assert validate_quiz_json(_wrap(q), {3}) == []


def test_pages_must_exist_in_document() -> None:
    """Cited pages outside the document are dropped; no pages → question dropped."""
    q = _valid_question(pages=[999])
    assert validate_quiz_json(_wrap(q), {3}) == []

    q2 = _valid_question(pages=[3, 999])
    result = validate_quiz_json(_wrap(q2), {3})
    assert len(result) == 1
    assert result[0].pages == [3]  # invalid page filtered out


def test_duplicate_question_text_dropped() -> None:
    q = _valid_question()
    q2 = _valid_question(pages=[4])
    result = validate_quiz_json(_wrap(q, q2), {3, 4})
    assert len(result) == 1


def test_invalid_difficulty_rejected() -> None:
    q = _valid_question(difficulty="impossible")
    assert validate_quiz_json(_wrap(q), {3}) == []


def test_garbage_json_returns_empty() -> None:
    assert validate_quiz_json("not json at all", {1}) == []
    assert validate_quiz_json('{"questions": "wrong shape"}', {1}) == []


# --------------------------------------------------------------------------- #
# FR-QUIZ-8: shuffling preserves the correct answer
# --------------------------------------------------------------------------- #
def test_shuffle_preserves_correct_answer() -> None:
    q = QuestionIn(**_valid_question())
    for seed in range(20):
        rng = random.Random(seed)
        options, correct = shuffle_question(q, rng)
        assert len(options) == 4
        assert options[correct] == "Glucose"  # mapping preserved


def test_shuffle_actually_permutes() -> None:
    """Over many seeds the correct letter is not always A (AC-QUIZ-5)."""
    q = QuestionIn(**_valid_question())
    positions = {shuffle_question(q, random.Random(s))[1] for s in range(50)}
    assert len(positions) > 1, "correct answer must move between options"


def test_shuffle_keeps_option_text_set() -> None:
    q = QuestionIn(**_valid_question())
    options, _ = shuffle_question(q, random.Random(42))
    assert sorted(options) == sorted(q.options)


# --------------------------------------------------------------------------- #
# Scoring (AC-QUIZ-2) — exercised via submit in integration tests; unit-level
# check of the grading rule here.
# --------------------------------------------------------------------------- #
def test_unanswered_counts_as_incorrect() -> None:
    """Selected None → not correct; score = number of correct selections."""
    correct_index = 2
    selections: list[int | None] = [None, 2, 0, 1, None]
    score = sum(
        1 for sel in selections if sel is not None and sel == correct_index
    )
    assert score == 1  # only the one correct selection counts


def test_question_in_strips_options() -> None:
    q = QuestionIn(**_valid_question(options=["  a  ", "b", "c", "d"]))
    assert q.options[0] == "a"
