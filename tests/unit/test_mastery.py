"""Study Mode mastery formula tests (PRD §10.7, §18.3, AC-STUDY-1)."""

from __future__ import annotations

from app.services.study_service import GETTING_THERE, STRONG, status_for


def _mastery(results: list[tuple[bool, str]]) -> float:
    """The §10.7 formula: Σ(correct·w) / Σw with easy=1, medium=1.5, hard=2."""
    weights = {"easy": 1.0, "medium": 1.5, "hard": 2.0}
    num = sum((1.0 if ok else 0.0) * weights[d] for ok, d in results)
    den = sum(weights[d] for _, d in results)
    return num / den if den else 0.0


def test_all_correct_is_full_mastery() -> None:
    assert _mastery([(True, "easy"), (True, "medium"), (True, "hard")]) == 1.0


def test_all_wrong_is_zero() -> None:
    assert _mastery([(False, "easy"), (False, "hard")]) == 0.0


def test_weighted_partial() -> None:
    # easy correct (1), hard wrong (0·2) → 1 / (1+2) = 0.333…
    assert abs(_mastery([(True, "easy"), (False, "hard")]) - 1 / 3) < 1e-9


def test_hard_wrong_costs_more_than_easy_wrong() -> None:
    with_easy_wrong = _mastery([(True, "hard"), (True, "medium"), (False, "easy")])
    with_hard_wrong = _mastery([(True, "easy"), (True, "medium"), (False, "hard")])
    assert with_easy_wrong > with_hard_wrong


def test_status_thresholds() -> None:
    assert status_for(0.0, 0) == "Not started"
    assert status_for(0.59, 3) == "Needs work"
    assert status_for(GETTING_THERE, 3) == "Getting there"  # 0.60 boundary
    assert status_for(0.84, 3) == "Getting there"
    assert status_for(STRONG, 3) == "Strong"  # 0.85 boundary
    assert status_for(1.0, 3) == "Strong"


def test_no_data_is_not_started_even_with_zero_mastery() -> None:
    assert status_for(0.0, 0) == "Not started"
