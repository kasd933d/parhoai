"""Shared types and enums used across ParhoAI layers (PRD §15).

`core/` must not import from other app layers (PRD §12.3 rule 5).
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["english", "simple_english", "roman_urdu"]

# Display labels for the language selector (UI-facing, kept here so pages and
# services agree on the mapping).
LANGUAGE_LABELS: dict[str, str] = {
    "english": "English",
    "simple_english": "Simple English",
    "roman_urdu": "Roman Urdu",
}


class DocumentStatus(str, Enum):
    """Processing lifecycle of an uploaded document (PRD FR-DOC-6)."""

    UPLOADED = "uploaded"
    EXTRACTING = "extracting"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class SummaryMode(str, Enum):
    """Summarizer output modes (PRD FR-SUM-1)."""

    SHORT = "short"
    DETAILED = "detailed"
    KEY_POINTS = "key_points"
    REVISION_NOTES = "revision_notes"
    TOPICS = "topics"


class SummaryLength(str, Enum):
    """Summary length guidance (PRD FR-SUM-2)."""

    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


class Difficulty(str, Enum):
    """Quiz difficulty levels (PRD §10.5)."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    MIXED = "mixed"


class Style(BaseModel):
    """Answer style selector carried with every AI request (PRD §15, §10.6).

    Styles compose: a message can be Roman Urdu *and* step-by-step.
    """

    language: Language = "english"
    step_by_step: bool = False
    with_examples: bool = False

    def key(self) -> str:
        """Compact persisted key, e.g. ``roman_urdu+steps`` (messages.style)."""
        parts: list[str] = [self.language]
        if self.step_by_step:
            parts.append("steps")
        if self.with_examples:
            parts.append("examples")
        return "+".join(parts)

    @classmethod
    def from_key(cls, key: str | None) -> Style:
        """Rebuild a Style from its persisted key (defaults if unknown)."""
        if not key:
            return cls()
        parts = key.split("+")
        language = (
            parts[0] if parts[0] in ("english", "simple_english", "roman_urdu") else "english"
        )
        return cls(
            language=language,  # type: ignore[arg-type]
            step_by_step="steps" in parts,
            with_examples="examples" in parts,
        )


class SourceCitation(BaseModel):
    """A single retrieved source shown under an answer (PRD FR-CHAT-3)."""

    chunk_id: str
    page: int
    score: float = Field(ge=0.0, le=1.0)
    snippet: str = ""  # <= 300 chars for display


class ChatAnswer(BaseModel):
    """Result of one grounded chat turn (PRD §15 chat_service)."""

    text: str
    sources: list[SourceCitation] = []
    found: bool = True  # False => not-found template was returned
