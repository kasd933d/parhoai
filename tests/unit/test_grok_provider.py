"""Grok (xAI) provider unit tests — PRD §18.3/§18.2, no network, no real key."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.ai.base import LLMResult
from app.ai.providers import grok_provider
from app.core.config import Settings
from app.core.errors import EmptyAIResponseError, ProviderNotConfiguredError


class _FakeCompletions:
    """Records create() kwargs and returns a canned chat completion."""

    def __init__(self, content: str = "hello from grok") -> None:
        self.content = content
        self.calls: list[dict] = []

    def create(self, **kwargs) -> SimpleNamespace:
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))],
            usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
        )


def _fake_client(completions: _FakeCompletions) -> SimpleNamespace:
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


def test_grok_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """No XAI_API_KEY → ProviderNotConfiguredError (never a raw SDK error)."""
    monkeypatch.setattr(
        grok_provider,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="grok", xai_api_key=""),
    )
    llm = grok_provider.GrokLLM(model="grok-test")
    with pytest.raises(ProviderNotConfiguredError):
        _ = llm.client


def test_grok_requires_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM_MODEL unset → fail fast before any network call."""
    monkeypatch.setattr(
        grok_provider,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="grok", llm_model="", xai_api_key="k"),
    )
    llm = grok_provider.GrokLLM()
    with pytest.raises(ProviderNotConfiguredError):
        llm.generate(system="s", prompt="p")


def test_grok_generate_maps_response() -> None:
    """generate() returns LLMResult with text, token usage and the model id."""
    completions = _FakeCompletions(content="Plants make food. [p.1]")
    llm = grok_provider.GrokLLM(model="grok-test")
    llm._client = _fake_client(completions)

    result = llm.generate(system="sys", prompt="q", temperature=0.2, max_output_tokens=700)

    assert isinstance(result, LLMResult)
    assert result.text == "Plants make food. [p.1]"
    assert result.input_tokens == 11
    assert result.output_tokens == 7
    assert result.model == "grok-test"

    call = completions.calls[0]
    assert call["model"] == "grok-test"
    assert call["max_tokens"] == 700
    assert call["temperature"] == 0.2
    assert call["messages"][0] == {"role": "system", "content": "sys"}
    assert call["messages"][1] == {"role": "user", "content": "q"}
    assert call["response_format"] is None


def test_grok_json_mode_sets_response_format() -> None:
    """Quiz JSON mode maps to response_format json_object (§13.7)."""
    completions = _FakeCompletions(content='{"ok": true}')
    llm = grok_provider.GrokLLM(model="grok-test")
    llm._client = _fake_client(completions)

    result = llm.generate(system="s", prompt="p", json_mode=True)

    assert completions.calls[0]["response_format"] == {"type": "json_object"}
    assert result.text == '{"ok": true}'


def test_grok_empty_content_raises() -> None:
    """Empty completion → EmptyAIResponseError (§17), retried-then-surfaced."""
    completions = _FakeCompletions(content="")
    llm = grok_provider.GrokLLM(model="grok-test")
    llm._client = _fake_client(completions)

    with pytest.raises(EmptyAIResponseError):
        llm.generate(system="s", prompt="p")


def test_factory_builds_grok_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM_PROVIDER=grok routes get_llm() to GrokLLM with the configured model."""
    from app.ai import factory

    settings = Settings(_env_file=None, llm_provider="grok", llm_model="grok-test", xai_api_key="k")
    monkeypatch.setattr(factory, "get_settings", lambda: settings)
    # GrokLLM resolves its default model via its own module-level get_settings.
    monkeypatch.setattr(grok_provider, "get_settings", lambda: settings)
    factory.reset_provider_cache()  # drop any instance cached by earlier tests
    try:
        llm = factory.get_llm()
        assert llm.name == "grok"
        assert llm.model == "grok-test"
    finally:
        factory.reset_provider_cache()
