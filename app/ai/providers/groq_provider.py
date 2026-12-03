"""Groq provider via its OpenAI-compatible API (PRD §12.1 alternative provider).

Only imported when ``LLM_PROVIDER=groq``. Model ID and key come from config.
"""

from __future__ import annotations

from app.ai.base import LLMResult
from app.ai.retry import call_with_retry
from app.core.config import get_settings
from app.core.errors import EmptyAIResponseError, ProviderNotConfiguredError
from app.core.logging import get_logger

log = get_logger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class GroqLLM:
    """OpenAI-compatible chat completions against Groq."""

    name = "groq"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or get_settings().llm_model
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI

            settings = get_settings()
            key = settings.groq_api_key.get_secret_value()
            if not key:
                raise ProviderNotConfiguredError()
            self._client = OpenAI(api_key=key, base_url=GROQ_BASE_URL)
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
