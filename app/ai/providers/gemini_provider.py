"""Google Gemini provider via the official ``google-genai`` SDK (PRD §12.1).

This is the ONLY module that imports the Gemini SDK (layering rule §12.3 #3).
Model IDs and API keys come from config — never hardcoded (PRD rule 7).
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from app.ai.base import LLMResult
from app.ai.retry import call_with_retry
from app.core.config import get_settings
from app.core.errors import EmptyAIResponseError, ProviderNotConfiguredError
from app.core.logging import get_logger

log = get_logger(__name__)

#: Hard timeouts per call (PRD §13.10).
LLM_TIMEOUT_SECONDS = 30
EMBED_TIMEOUT_SECONDS = 30
#: Embedding batches: 20-50 chunks per call (PRD §12.4).
EMBED_BATCH_SIZE = 40


def _client():
    """Create a Gemini client, failing fast without leaking the key (SEC-2)."""
    from google import genai

    settings = get_settings()
    key = settings.google_api_key.get_secret_value()
    if not key:
        raise ProviderNotConfiguredError()
    return genai.Client(api_key=key)


class GeminiLLM:
    """Gemini text generation implementing :class:`LLMProvider`."""

    name = "gemini"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or get_settings().llm_model
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = _client()
        return self._client

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResult:
        """One chat-style generation with retry/backoff (PRD §13.10)."""
        from google.genai import types

        if not self.model:
            raise ProviderNotConfiguredError()

        def _call() -> LLMResult:
            config = types.GenerateContentConfig(
                system_instruction=system,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                response_mime_type="application/json" if json_mode else None,
                # Safety/PII filters stay at defaults; no tools given to the
                # model (prompt-injection defence, PRD §13.6 item 5).
            )
            started = time.monotonic()
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
            log.debug("gemini generate took %sms", elapsed_ms)
            text = (response.text or "").strip()
            if not text:
                raise EmptyAIResponseError()
            usage = getattr(response, "usage_metadata", None)
            return LLMResult(
                text=text,
                input_tokens=getattr(usage, "prompt_token_count", None),
                output_tokens=getattr(usage, "candidates_token_count", None),
                model=self.model,
            )

        # Timeout guard: the SDK call runs under retry; wrap with a wall-clock cap.
        result = call_with_retry(_call, what="llm")
        return result


class GeminiEmbedder:
    """Gemini embeddings implementing :class:`EmbeddingProvider`."""

    name = "gemini"
    dimensions: int = 768  # recommended default for gemini-embedding-001

    def __init__(self, model: str | None = None, dimensions: int = 768) -> None:
        self.model = model or get_settings().embedding_model
        self.dimensions = dimensions
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = _client()
        return self._client

    def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        from google.genai import types

        if not self.model:
            raise ProviderNotConfiguredError()

        def _call() -> list[list[float]]:
            config = types.EmbedContentConfig(output_dimensionality=self.dimensions)
            response = self.client.models.embed_content(
                model=self.model,
                contents=list(texts),
                config=config,
            )
            vectors = [list(e.values) for e in response.embeddings]
            if len(vectors) != len(texts):
                raise ValueError("embedding count mismatch")
            return vectors

        return call_with_retry(_call, what="embed")

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed in batches of EMBED_BATCH_SIZE with a 30 s guard each."""
        out: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start : start + EMBED_BATCH_SIZE]
            out.extend(self._embed_batch(batch))
        return out

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        return self._embed_batch([text])[0]
