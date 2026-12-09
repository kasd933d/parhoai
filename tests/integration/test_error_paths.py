"""Integration: §17 error-path fault-injection suite (PRD §16, §17, §18.4).

Injects AI/DB faults and asserts the *verbatim* §17 user messages surface to
the caller (the pages show ``user_message`` unchanged) with no internals
leaking. Fake providers exist ONLY here (PRD rule 5).
"""

from __future__ import annotations

import uuid

import pytest

from app.ai.factory import reset_provider_cache
from app.ai.retry import MAX_RETRY_AFTER_SECONDS, call_with_retry
from app.core.errors import (
    AIQuotaExceededError,
    AIRateLimitedError,
    AIUnavailableError,
    DatabaseError,
    EmbeddingError,
    EmptyAIResponseError,
    NotFoundError,
    ProviderNotConfiguredError,
    QuizGenerationError,
)
from app.db.engine import session_scope
from app.db.repositories import documents as docs_repo
from app.services import chat_service, document_service, quiz_service
from tests.conftest import FakeEmbedder, FakeLLM
from tests.fixtures import pdf_factory


# --------------------------------------------------------------------------- #
# Fixtures (fakes only in tests — PRD §18.2)
# --------------------------------------------------------------------------- #
@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    """Route the provider factory to deterministic fakes (tests only)."""
    llm = FakeLLM(reply="Plants make food using sunlight. [p.1]")
    embedder = FakeEmbedder()
    monkeypatch.setattr("app.ai.factory.get_llm", lambda: llm)
    monkeypatch.setattr("app.ai.factory.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.chat_service.get_llm", lambda: llm)
    monkeypatch.setattr("app.services.chat_service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.document_service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.quiz_service.get_llm", lambda: llm)
    reset_provider_cache()
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(
        "app.ai.rag.retriever.get_settings",
        lambda: settings.model_copy(update={"min_similarity": -1.0}),
    )
    yield llm, embedder
    reset_provider_cache()


@pytest.fixture()
def user_id() -> uuid.UUID:
    from app.services import auth_service

    return auth_service.register(f"e{uuid.uuid4().hex[:8]}@test.com", "Study2026").id


@pytest.fixture()
def ready_doc(user_id: uuid.UUID) -> uuid.UUID:
    doc = document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert doc.status == "ready"
    return doc.id


class _HTTPError(Exception):
    """Provider-style HTTP error carrying a status code (duck-typed, §13.10)."""

    def __init__(self, status: int, message: str = "") -> None:
        super().__init__(message or f"status {status}")
        self.code = status
        self.message = message
        self.headers: dict[str, str] = {}


# --------------------------------------------------------------------------- #
# call_with_retry (PRD §13.10) — transient/ permanent / quota / empty handling
# --------------------------------------------------------------------------- #
def test_timeout_retries_three_times_then_unavailable() -> None:
    calls = {"n": 0}
    sleeps: list[float] = []

    def fn() -> str:
        calls["n"] += 1
        raise TimeoutError("read timed out")

    with pytest.raises(AIUnavailableError) as exc:
        call_with_retry(fn, what="llm", sleep=sleeps.append)
    assert calls["n"] == 3
    assert len(sleeps) == 2  # backoff between attempts, never a final sleep
    assert str(exc.value) == "Couldn't reach the AI service. Check your connection and try again."


def test_rate_limit_429_surfaces_busy_message_without_retry() -> None:
    calls = {"n": 0}

    def fn() -> str:
        calls["n"] += 1
        raise _HTTPError(429, "Too many requests")

    with pytest.raises(AIRateLimitedError) as exc:
        call_with_retry(fn, what="llm", sleep=lambda _s: None)
    assert calls["n"] == 1  # no Retry-After → surface immediately
    assert str(exc.value) == "The AI service is busy. Please try again in a minute."


def test_429_with_quota_body_surfaces_quota_message() -> None:
    def fn() -> str:
        raise _HTTPError(429, "Quota exceeded for today")

    with pytest.raises(AIQuotaExceededError) as exc:
        call_with_retry(fn, what="llm", sleep=lambda _s: None)
    assert str(exc.value) == "Today's AI limit has been reached. Please try again later."


def test_429_body_retry_delay_is_honoured_then_succeeds() -> None:
    """Bug #31 (found live 9 Dec 2026): Google's embed 429 carries the wait
    window in the *body* ("Please retry in 47.87s"), not a Retry-After header —
    the delay must be honoured instead of surfacing immediately, or every
    multi-batch document ingest on the free tier fails at batch 3/100 RPM."""
    calls = {"n": 0}
    sleeps: list[float] = []

    def fn() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _HTTPError(
                429,
                "RESOURCE_EXHAUSTED. Quota exceeded for metric "
                "embed_content_free_tier_requests, limit: 100. "
                "Please retry in 47.878499795s.",
            )
        return "ok"

    assert call_with_retry(fn, what="embed", sleep=sleeps.append) == "ok"
    assert calls["n"] == 2
    assert sleeps == [pytest.approx(47.878499795)]


def test_429_body_retry_delay_is_capped_at_provider_max() -> None:
    """A body delay above the cap sleeps MAX_RETRY_AFTER_SECONDS, not longer."""
    calls = {"n": 0}
    sleeps: list[float] = []

    def fn() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _HTTPError(429, "Please retry in 600s.")
        return "ok"

    assert call_with_retry(fn, what="embed", sleep=sleeps.append) == "ok"
    assert calls["n"] == 2
    assert sleeps == [MAX_RETRY_AFTER_SECONDS]


def test_bad_request_400_is_not_retried() -> None:
    calls = {"n": 0}

    def fn() -> str:
        calls["n"] += 1
        raise _HTTPError(400, "invalid request")

    with pytest.raises(AIUnavailableError):
        call_with_retry(fn, what="llm", sleep=lambda _s: None)
    assert calls["n"] == 1  # permanent client error: never retried


def test_provider_not_configured_passes_through_verbatim() -> None:
    calls = {"n": 0}

    def fn() -> str:
        calls["n"] += 1
        raise ProviderNotConfiguredError()

    with pytest.raises(ProviderNotConfiguredError) as exc:
        call_with_retry(fn, what="llm", sleep=lambda _s: None)
    assert calls["n"] == 1  # never re-wrapped into a generic AI error
    assert str(exc.value) == "AI provider is not configured. Set the API key in your environment."


def test_empty_response_auto_retries_once_then_raises() -> None:
    calls = {"n": 0}

    def fn() -> str:
        calls["n"] += 1
        raise EmptyAIResponseError()

    with pytest.raises(EmptyAIResponseError) as exc:
        call_with_retry(fn, what="llm", sleep=lambda _s: None)
    assert calls["n"] == 2  # §17 recovery: exactly one automatic retry
    assert str(exc.value) == "The AI returned an empty answer. Please try again."


def test_empty_response_recovers_on_second_attempt() -> None:
    calls = {"n": 0}

    def fn() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise EmptyAIResponseError()
        return "recovered"

    assert call_with_retry(fn, what="llm", sleep=lambda _s: None) == "recovered"
    assert calls["n"] == 2


# --------------------------------------------------------------------------- #
# Chat (FR-CHAT) — §17 messages propagate verbatim, nothing persisted
# --------------------------------------------------------------------------- #
def test_chat_ai_unavailable_keeps_verbatim_message(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    llm, _ = fake_ai
    llm.fail = AIUnavailableError()
    session = chat_service.get_or_create_session(user_id, ready_doc)
    with pytest.raises(AIUnavailableError) as exc:
        chat_service.ask(user_id, session.id, "What does the document say about photosynthesis?")
    assert str(exc.value) == "Couldn't reach the AI service. Check your connection and try again."
    # FR-CHAT-8: a failed answer is never persisted.
    assert chat_service.history(user_id, session.id) == []


def test_chat_empty_response_keeps_verbatim_message(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    llm, _ = fake_ai
    llm.reply = ""  # provider returned nothing → app-level §17 check
    session = chat_service.get_or_create_session(user_id, ready_doc)
    with pytest.raises(EmptyAIResponseError) as exc:
        chat_service.ask(user_id, session.id, "Summarise the key idea of this document.")
    assert str(exc.value) == "The AI returned an empty answer. Please try again."
    assert chat_service.history(user_id, session.id) == []


# --------------------------------------------------------------------------- #
# Quiz (FR-QUIZ-3) — invalid model output → clear §17 message, no partial quiz
# --------------------------------------------------------------------------- #
def test_quiz_invalid_json_keeps_verbatim_message(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    llm, _ = fake_ai
    llm.reply = "this is not json"
    with pytest.raises(QuizGenerationError) as exc:
        quiz_service.generate(user_id, ready_doc, n=5)
    assert str(exc.value) == "Couldn't build the quiz this time. Please try again."
    assert quiz_service.history(user_id, ready_doc) == []  # no partial quiz stored


# --------------------------------------------------------------------------- #
# Configuration (SEC-2 / §17 "not configured")
# --------------------------------------------------------------------------- #
def test_gemini_without_model_id_raises_config_error() -> None:
    from app.ai.providers.gemini_provider import GeminiLLM

    llm = GeminiLLM(model="placeholder")
    llm.model = ""  # simulate unset LLM_MODEL (env-only config, D4)
    with pytest.raises(ProviderNotConfiguredError) as exc:
        llm.generate(system="sys", prompt="hi")
    assert str(exc.value) == "AI provider is not configured. Set the API key in your environment."


def test_ai_configured_is_false_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from pydantic import SecretStr

    from app.ai import factory
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(
        factory,
        "get_settings",
        lambda: settings.model_copy(
            update={
                "google_api_key": SecretStr(""),
                "llm_provider": "gemini",
                "embedding_provider": "gemini",
            }
        ),
    )
    assert factory.ai_configured() is False


# --------------------------------------------------------------------------- #
# Ingestion (FR-DOC-6) — mid-index embedding failure → failed row + §17 message
# --------------------------------------------------------------------------- #
def test_embedding_failure_marks_document_failed(
    user_id: uuid.UUID, fake_ai, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, embedder = fake_ai

    def boom(_texts: list[str]) -> list[list[float]]:
        raise ConnectionError("network down")

    monkeypatch.setattr(embedder, "embed_documents", boom)
    with pytest.raises(EmbeddingError) as exc:
        document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert str(exc.value) == "Indexing failed. Press Retry."
    with session_scope() as session:
        docs = docs_repo.list_documents(session, user_id)
    assert len(docs) == 1
    assert docs[0].status == "failed"  # never left as ready/processing


# --------------------------------------------------------------------------- #
# Storage (§17 "DB failure") — SQLAlchemy error → safe message, no SQL leaked
# --------------------------------------------------------------------------- #
def test_db_failure_surfaces_safe_message_without_internals() -> None:
    from sqlalchemy import text

    with pytest.raises(DatabaseError) as exc:
        with session_scope() as session:
            session.execute(text("SELECT * FROM no_such_table"))
    message = str(exc.value)
    assert message == "Something went wrong saving your data. Please try again."
    assert "no_such_table" not in message and "SELECT" not in message  # SEC-10
    assert exc.value.code == "database_error"


# --------------------------------------------------------------------------- #
# Isolation (SEC-6) — foreign quiz ids look like missing rows
# --------------------------------------------------------------------------- #
def test_foreign_quiz_is_not_found(user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai) -> None:
    from app.services import auth_service
    from tests.integration.test_quiz_flow import QUIZ_JSON

    llm, _ = fake_ai
    llm.reply = QUIZ_JSON
    other = auth_service.register(f"x{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    their_doc = document_service.ingest_pdf(
        other.id, "their.pdf", pdf_factory.one_page_pdf("their notes " * 40)
    )
    quiz = quiz_service.generate(other.id, their_doc.id, n=5)
    with pytest.raises(NotFoundError):
        quiz_service.get_quiz(user_id, quiz.id)
    with pytest.raises(NotFoundError):
        quiz_service.get_questions(user_id, quiz.id)
    with pytest.raises(NotFoundError):
        quiz_service.submit(user_id, quiz.id, {})
