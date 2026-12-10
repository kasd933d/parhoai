"""Application configuration via environment variables (PRD §12.1, SEC-2).

Loads `.env` (python-dotenv) plus Streamlit secrets, validates with Pydantic,
and **fails fast** with a clear message when a required production variable is
missing. Config values are never printed or logged.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root = two levels up from app/core/config.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_streamlit_secrets() -> dict[str, str]:
    """Mirror Streamlit `secrets.toml` into env vars (production deployment).

    On Streamlit Community Cloud there is no `.env` file; secrets are provided
    via `.streamlit/secrets.toml`. Values never appear in logs.
    """
    try:
        import streamlit as st  # local import: core must stay importable without Streamlit

        return {k: str(v) for k, v in st.secrets.items()}
    except Exception:  # noqa: BLE001 - no secrets file / not running under Streamlit
        return {}


class Settings(BaseSettings):
    """Typed application settings (PRD §20.1)."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- App ---
    app_env: str = "development"
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'parhoai.db'}"

    # --- AI providers (model IDs only from env — never hardcoded, PRD rule 7) ---
    llm_provider: str = "gemini"
    llm_model: str = ""
    embedding_provider: str = "gemini"
    embedding_model: str = ""
    # SecretStr: never printed in repr()/model_dump() (SEC-2).
    google_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    xai_api_key: SecretStr = SecretStr("")

    # --- Limits (PRD FR-DOC-2, NFR-9) ---
    max_upload_mb: int = Field(default=10, ge=1, le=100)
    max_pages: int = Field(default=150, ge=1, le=2000)
    max_docs_per_user: int = Field(default=5, ge=1, le=100)
    ai_requests_per_10_min: int = Field(default=20, ge=1)
    ai_requests_per_day: int = Field(default=100, ge=1)

    # --- Persistent login (PRD §10.1 item 5, milestone M10) ---
    #: Lifetime of the login cookie and its server-side session row.
    session_ttl_days: int = Field(default=7, ge=1, le=90)

    # --- RAG tunables (PRD §13.3) ---
    chunk_size: int = Field(default=1000, ge=200)
    chunk_overlap: int = Field(default=150, ge=0)
    top_k: int = Field(default=5, ge=1, le=20)
    #: Below this cosine score a retrieved chunk is irrelevant (FR-CHAT-4).
    #: Tuned by V10 (`scripts/eval_retrieval.py --mode real`, 8 Dec 2026):
    #: 0.35 let 20/20 out-of-doc questions through with real Gemini embeddings,
    #: while 0.55 keeps 20/20 in-doc questions answerable (min score 0.639)
    #: and refuses 19/20 out-of-doc at retrieval level.
    min_similarity: float = Field(default=0.55, ge=0.0, le=1.0)

    # --- Retrieval stretch features (PRD §13.4, milestone M10) ---
    #: MMR diversity: 1.0 = off (pure cosine); < 1.0 penalises near-duplicates.
    retrieval_mmr_lambda: float = Field(default=0.7, ge=0.0, le=1.0)
    #: BM25 keyword fusion for exact-term queries (PRD: only if retrieval
    #: tests show misses — offline eval currently reports none, so default off).
    retrieval_hybrid: bool = False
    #: Cosine top-N considered when re-ranking (MMR/fusion candidate pool).
    retrieval_candidate_pool: int = Field(default=30, ge=5, le=200)

    # --- Ingestion thresholds (PRD §10.2) ---
    min_total_chars: int = Field(default=200, ge=0)
    min_page_chars: int = Field(default=50, ge=0)
    min_text_page_ratio: float = Field(default=0.3, ge=0.0, le=1.0)

    @field_validator("llm_model", "embedding_model", mode="before")
    @classmethod
    def _strip_placeholders(cls, v: object) -> object:
        """Treat PRD placeholder text as unset so we can detect missing config."""
        if isinstance(v, str) and v.strip().upper().startswith("REPLACE_WITH"):
            return ""
        return v

    @field_validator("database_url", mode="before")
    @classmethod
    def _pin_sqlalchemy_driver(cls, v: object) -> object:
        """Route hosted-Postgres URLs to the installed driver (psycopg 3).

        Neon emits ``postgres://…`` (often with ``?sslmode=require``), but a
        bare ``postgres://``/``postgresql://`` scheme makes SQLAlchemy default
        to psycopg2 — not installed (the project pins ``psycopg[binary]``,
        PRD §20). Pin the driver explicitly; SQLite URLs pass through.
        """
        if not isinstance(v, str):
            return v
        if v.startswith(("postgres://", "postgresql://")):
            return "postgresql+psycopg://" + v.split("://", 1)[1]
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def llm_key_configured(self) -> bool:
        """True when the active LLM provider has an API key present."""
        if self.llm_provider == "gemini":
            return bool(self.google_api_key.get_secret_value())
        if self.llm_provider == "groq":
            return bool(self.groq_api_key.get_secret_value())
        if self.llm_provider == "grok":
            return bool(self.xai_api_key.get_secret_value())
        return False

    @property
    def embedding_key_configured(self) -> bool:
        """True when the active embedding provider can authenticate."""
        if self.embedding_provider == "local":
            return True  # local model needs no key
        return bool(self.google_api_key.get_secret_value())


def _apply_streamlit_secrets() -> None:
    """Copy Streamlit secrets into process env before Settings loads them."""
    for key, value in _load_streamlit_secrets().items():
        os.environ.setdefault(key, value)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings instance (process-wide singleton).

    Raises:
        pydantic.ValidationError: if required variables are missing/invalid —
            this is the "fail fast" behaviour required by SEC-2.
    """
    _apply_streamlit_secrets()
    return Settings()


def reset_settings_cache() -> None:
    """Test helper: clear the cached settings (used when env changes)."""
    get_settings.cache_clear()
