"""Grok provider via xAI's OpenAI-compatible API (PRD §12.1 alternative provider).

Only imported when ``LLM_PROVIDER=grok``. Model ID and key come from config —
never hardcoded (PRD rule 7). xAI's API base is ``https://api.x.ai/v1``.
"""

from __future__ import annotations

from collections.abc import Iterator

from app.ai.base import LLMResult
from app.ai.retry import call_with_retry, to_parho_error
from app.core.config import get_settings
from app.core.errors import EmptyAIResponseError, ParhoError, ProviderNotConfiguredError
from app.core.logging import get_logger

log = get_logger(__name__)

GROK_BASE_URL = "https://api.x.ai/v1"


class GrokLLM:
    """OpenAI-compatible chat completions against xAI (Grok)."""

    name = "grok"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or get_settings().llm_model
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI

            settings = get_settings()
            key = settings.xai_api_key.get_secret_value()
            if not key:
                raise ProviderNotConfiguredError()
            self._client = OpenAI(api_key=key, base_url=GROK_BASE_URL)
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
        """One chat completion with retry/backoff."""
        if not self.model:
            raise ProviderNotConfiguredError()

        def _call() -> LLMResult:
            response = self.client.chat.completions.create(
                model=self.model,
                temperature=temperature,
                max_tokens=max_output_tokens,
                response_format={"type": "json_object"} if json_mode else None,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            )
            text = (response.choices[0].message.content or "").strip()
            if not text:
                raise EmptyAIResponseError()
            usage = getattr(response, "usage", None)
            return LLMResult(
                text=text,
                input_tokens=getattr(usage, "prompt_tokens", None),
                output_tokens=getattr(usage, "completion_tokens", None),
                model=self.model,
            )

        return call_with_retry(_call, what="llm")

    def stream(
        self,
        *,
        system: str,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        json_mode: bool = False,
    ) -> Iterator[str]:
        """Stream text deltas from the OpenAI-compatible endpoint (FR-CHAT-9).

        Setup (first delta) runs under retry; later failures are mapped to
        §17 messages via :func:`to_parho_error` (the stream can't be replayed).
        """
        if not self.model:
            raise ProviderNotConfiguredError()

        def _start() -> tuple[Iterator, str]:
            response = self.client.chat.completions.create(
                model=self.model,
                temperature=temperature,
                max_tokens=max_output_tokens,
                response_format={"type": "json_object"} if json_mode else None,
                stream=True,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            )
            iterator = iter(response)
            for chunk in iterator:
                choices = getattr(chunk, "choices", None)
                delta = choices[0].delta.content if choices else None
                if delta:
                    return iterator, delta
            raise EmptyAIResponseError()

        iterator, first = call_with_retry(_start, what="llm")
        yield first
        try:
            for chunk in iterator:
                choices = getattr(chunk, "choices", None)
                delta = choices[0].delta.content if choices else None
                if delta:
                    yield delta
        except ParhoError:
            raise
        except Exception as exc:  # noqa: BLE001 - mapped to a safe §17 message
            raise to_parho_error(exc) from exc
