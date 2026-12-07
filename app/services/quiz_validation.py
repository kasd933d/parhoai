"""Quiz JSON contract, validation and server-side shuffling (PRD §10.5).

Split from :mod:`app.services.quiz_service` for the NFR-7 module-size guideline.
Invalid items are dropped (FR-QUIZ-3) and correct option positions are shuffled
server-side (FR-QUIZ-8).
"""

from __future__ import annotations

import json
import random

from pydantic import BaseModel, Field, field_validator

from app.core.logging import get_logger

log = get_logger(__name__)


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
