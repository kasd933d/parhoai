"""Config loader tests (PRD §18.3: config fails fast)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.core.config import Settings, get_settings, reset_settings_cache


def test_defaults_match_prd() -> None:
    """PRD §10.2/§13.3 defaults come through when env doesn't override."""
    s = Settings(_env_file=None)
    assert s.max_upload_mb == 10
    assert s.max_pages == 150
    assert s.max_docs_per_user == 5
    assert s.chunk_size == 1000
    assert s.chunk_overlap == 150
    assert s.top_k == 5
    assert s.min_similarity == 0.55
    assert s.min_total_chars == 200
    assert s.min_page_chars == 50
    assert s.min_text_page_ratio == 0.3


def test_placeholder_model_ids_treated_as_unset() -> None:
    """PRD .env.example placeholders must not count as configured (SEC-2)."""
    s = Settings(_env_file=None, llm_model="REPLACE_WITH_MODEL_ID")
    assert s.llm_model == ""
    assert not s.llm_key_configured or s.google_api_key  # key drives this, not model


def test_fails_fast_on_invalid_limits() -> None:
    """Out-of-range values are rejected at load time."""
    with pytest.raises(PydanticValidationError):
        Settings(_env_file=None, max_pages=0)
    with pytest.raises(PydanticValidationError):
        Settings(_env_file=None, min_similarity=2.0)


def test_key_configuration_flags() -> None:
    """Provider key flags reflect the active provider only."""
    s = Settings(_env_file=None, llm_provider="gemini", google_api_key="")
    assert s.llm_key_configured is False
    s2 = Settings(_env_file=None, llm_provider="gemini", google_api_key="x")
    assert s2.llm_key_configured is True
    s3 = Settings(_env_file=None, llm_provider="groq", groq_api_key="y", google_api_key="")
    assert s3.llm_key_configured is True
    s5 = Settings(_env_file=None, llm_provider="grok", xai_api_key="z", google_api_key="")
    assert s5.llm_key_configured is True
    s6 = Settings(_env_file=None, llm_provider="grok", xai_api_key="", google_api_key="")
    assert s6.llm_key_configured is False
    # local embeddings need no key
    s4 = Settings(_env_file=None, embedding_provider="local", google_api_key="")
    assert s4.embedding_key_configured is True


def test_get_settings_cached_and_respects_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_settings() is a process-wide singleton; cache resets on demand."""
    reset_settings_cache()
    a = get_settings()
    b = get_settings()
    assert a is b
    monkeypatch.setenv("MAX_PAGES", "42")
    reset_settings_cache()
    try:
        assert get_settings().max_pages == 42
    finally:
        monkeypatch.delenv("MAX_PAGES", raising=False)
        reset_settings_cache()
    assert get_settings().max_pages == 150


def test_production_flag() -> None:
    assert Settings(_env_file=None, app_env="production").is_production is True
    assert Settings(_env_file=None, app_env="development").is_production is False


def test_no_secret_values_in_repr() -> None:
    """SEC-2: never print config values — ensure repr hides the API key."""
    s = Settings(_env_file=None, google_api_key="super-secret-key-123")
    assert "super-secret-key-123" not in repr(s)
    assert "super-secret-key-123" not in str(s.model_dump())
