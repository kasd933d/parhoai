"""Shared pytest fixtures (PRD §18).

- Temporary SQLite database per test (isolated, no real data)
- Fake LLM/embedder providers — tests only, never app code (PRD rule 5)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Make the project importable when running pytest from any directory.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# Configure a test database BEFORE app modules read settings.
# LLM/EMBEDDING providers are NOT pinned here: Settings defaults to gemini when
# no .env exists (CI), while a real .env must flow through for RUN_LIVE tests.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["APP_ENV"] = "development"

from streamlit.runtime.pages_manager import PagesManager  # noqa: E402

from app.core.config import reset_settings_cache  # noqa: E402
from app.core.errors import AIUnavailableError  # noqa: E402
from app.db.engine import get_engine, reset_engine, session_scope  # noqa: E402
from app.db.models import Base  # noqa: E402

reset_settings_cache()
reset_engine()

# --------------------------------------------------------------------------- #
# Keep AppTest on Streamlit's v2 navigation (st.navigation), not legacy MPA v1
# --------------------------------------------------------------------------- #
# Streamlit treats a `pages/` folder next to the main script as the legacy v1
# multipage layout and then runs `_mpa_v1()` INSTEAD of app/main.py
# (runtime/scriptrunner/script_runner.py). `st.navigation()` disables that
# detection (commands/navigation.py), but `AppTest.run()` resets the flag to
# None before EVERY run (testing/v1/app_test.py), so from its second run on
# AppTest would execute app/pages/1_Dashboard.py directly and never reach
# main.py — no auth gate, no register form, no sidebar. Force the v2 behaviour
# the real server settles on after its first st.navigation() call, so every
# AppTest run executes the real entrypoint.
_original_pages_init = PagesManager.__init__


def _force_v2_navigation(self, main_script_path, script_cache=None, **kwargs):  # type: ignore[no-untyped-def]
    _original_pages_init(self, main_script_path, script_cache, **kwargs)
    PagesManager.uses_pages_directory = False


PagesManager.__init__ = _force_v2_navigation  # type: ignore[method-assign]


@pytest.fixture(scope="session", autouse=True)
def _test_engine() -> object:
    """Create the schema once per test session on the in-memory DB."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    yield engine
    reset_engine()


@pytest.fixture(autouse=True)
def clean_tables() -> None:
    """Truncate all tables between tests so cases never leak state."""
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture()
def session():
    """A committed transaction scope for arranging test data."""
    with session_scope() as s:
        yield s


# --------------------------------------------------------------------------- #
# Fake AI providers (tests only — PRD §18.2)
# --------------------------------------------------------------------------- #
class FakeLLM:
    """Deterministic LLM stub implementing the LLMProvider protocol."""

    name = "fake"

    def __init__(self, reply: str = "FAKE_ANSWER", fail: Exception | None = None) -> None:
        self.reply = reply
        self.fail = fail
        self.calls: list[dict] = []

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        json_mode: bool = False,
    ) -> object:
        from app.ai.base import LLMResult

        self.calls.append({"system": system, "prompt": prompt, "json_mode": json_mode})
        if self.fail is not None:
            raise self.fail
        return LLMResult(text=self.reply, input_tokens=10, output_tokens=10, model="fake-model")


class FakeEmbedder:
    """Deterministic embedder: same text → same vector (tests only)."""

    name = "fake"
    dimensions = 8

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)

    @staticmethod
    def _vec(text: str) -> list[float]:
        # Hash-based pseudo-embedding: stable across runs, dimension 8.
        import hashlib

        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [(b / 255.0) * 2 - 1 for b in digest[:8]]


class FakeStreamingLLM:
    """Streaming LLM stub implementing generate() + stream() (FR-CHAT-9, M10).

    ``stream()`` returns an iterator of text deltas; set ``fail_after`` to
    raise mid-stream (nothing must then be persisted). Tests only (PRD rule 5).
    """

    name = "fake"

    def __init__(
        self,
        deltas: list[str] | None = None,
        reply: str = "Plants make food using sunlight. [p.1]",
    ) -> None:
        self.deltas = (
            deltas if deltas is not None else ["Plants make ", "food using sunlight. [p.1]"]
        )
        self.reply = reply  # used by generate() (rewrite / citation retry)
        self.fail_after: int | None = None  # raise once this many deltas were yielded
        self.stream_calls: list[dict] = []
        self.generate_calls: list[dict] = []

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        json_mode: bool = False,
    ) -> object:
        from app.ai.base import LLMResult

        self.generate_calls.append({"system": system, "prompt": prompt, "json_mode": json_mode})
        return LLMResult(text=self.reply, input_tokens=10, output_tokens=10, model="fake-model")

    def stream(
        self,
        *,
        system: str,
        prompt: str,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        json_mode: bool = False,
    ):
        self.stream_calls.append({"system": system, "prompt": prompt, "json_mode": json_mode})
        deltas = list(self.deltas)
        fail_after = self.fail_after

        def _gen():
            for i, delta in enumerate(deltas):
                if fail_after is not None and i >= fail_after:
                    raise AIUnavailableError()
                yield delta

        return _gen()


@pytest.fixture()
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture()
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()
