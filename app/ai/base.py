"""Provider-agnostic AI contracts (PRD §13.1).

Only ``ai/providers/*`` may import provider SDKs; everything else depends on
these Protocols so swapping Gemini ↔ Groq needs no changes elsewhere.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field


class LLMResult(BaseModel):
    """Result of one generation call."""

    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    model: str


class EmbeddingBatch(BaseModel):
    """Result of one embedding call with usage metadata."""

    vectors: list[list[float]] = Field(default_factory=list)
    input_tokens: int | None = None
    model: str = ""


@runtime_checkable
class LLMProvider(Protocol):
    """Text generation contract (PRD §13.1)."""

    name: str

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResult:
        """Return generated text (raises mapped ParhoAI errors on failure)."""
        ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Embedding contract (PRD §13.1)."""

    name: str
    dimensions: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of documents."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        ...
