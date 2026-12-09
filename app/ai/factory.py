"""Provider selection from configuration (PRD §13.1).

Changing provider requires edits ONLY in ``ai/providers/`` and ``.env``.
Instances are cached per process (client reuse).
"""

from __future__ import annotations

from functools import lru_cache

from app.ai.base import EmbeddingProvider, LLMProvider
from app.core.config import get_settings
from app.core.errors import ProviderNotConfiguredError
from app.core.logging import get_logger

log = get_logger(__name__)


@lru_cache(maxsize=1)
def get_llm() -> LLMProvider:
    """Return the configured LLM provider (gemini | groq | grok)."""
    settings = get_settings()
    provider = settings.llm_provider.lower()
    if provider == "gemini":
        from app.ai.providers.gemini_provider import GeminiLLM

        return GeminiLLM()
    if provider == "groq":
        from app.ai.providers.groq_provider import GroqLLM

        return GroqLLM()
    if provider == "grok":
        from app.ai.providers.grok_provider import GrokLLM

        return GrokLLM()
    raise ProviderNotConfiguredError(f"Unknown LLM_PROVIDER: {provider}")


@lru_cache(maxsize=1)
def get_embedder() -> EmbeddingProvider:
    """Return the configured embedding provider (gemini | local)."""
    settings = get_settings()
    provider = settings.embedding_provider.lower()
    if provider == "gemini":
        from app.ai.providers.gemini_provider import GeminiEmbedder

        return GeminiEmbedder()
    if provider == "local":
        from app.ai.providers.local_embedder import LocalEmbedder

        return LocalEmbedder()
    raise ProviderNotConfiguredError(f"Unknown EMBEDDING_PROVIDER: {provider}")


def ai_configured() -> bool:
    """True when both providers can authenticate (used by the setup page)."""
    settings = get_settings()
    return settings.llm_key_configured and settings.embedding_key_configured


def reset_provider_cache() -> None:
    """Test helper: drop cached provider instances.

    Uses the original ``lru_cache`` wrappers captured at import time so it
    still works when tests monkeypatch the module-level ``get_llm``/
    ``get_embedder`` names with plain fakes.
    """
    _llm_factory.cache_clear()
    _embedder_factory.cache_clear()


# Original wrappers, captured before any test can patch the module globals.
_llm_factory = get_llm
_embedder_factory = get_embedder
