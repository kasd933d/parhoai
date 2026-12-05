"""Integration: streaming chat (FR-CHAT-9, milestone M10).

Fake streaming providers exist ONLY in tests (PRD rule 5). Covers:

* streamed deltas join to exactly the persisted answer + sources,
* setup failures raise eagerly (before any iterator exists → no empty bubble),
* a mid-stream failure persists nothing (FR-CHAT-8),
* non-streaming providers fall back to a single delta,
* local replies / not-found gate / citation retry / NOT_FOUND token.
"""

from __future__ import annotations

import uuid

import pytest

from app.ai.factory import reset_provider_cache
from app.core.errors import (
    AIUnavailableError,
    EmptyAIResponseError,
    InputTooLongError,
    NotFoundError,
)
from app.core.types import Style
from app.services import auth_service, chat_service, document_service
from tests.conftest import FakeEmbedder, FakeLLM, FakeStreamingLLM
from tests.fixtures import pdf_factory


@pytest.fixture(autouse=True)
def fake_stream_ai(monkeypatch: pytest.MonkeyPatch):
    """Route chat to a deterministic streaming fake (tests only)."""
    llm = FakeStreamingLLM()
    embedder = FakeEmbedder()
    monkeypatch.setattr("app.ai.factory.get_llm", lambda: llm)
    monkeypatch.setattr("app.ai.factory.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.chat_service.get_llm", lambda: llm)
    monkeypatch.setattr("app.services.chat_service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.document_service.get_embedder", lambda: embedder)
    reset_provider_cache()
    from app.core.config import get_settings

    settings = get_settings()
    # Hash-based fake embeddings are not semantic → open the gate (D-style test
    # setup shared with test_rag_flow); retrieval itself returns real chunks.
    monkeypatch.setattr(
        "app.ai.rag.retriever.get_settings",
        lambda: settings.model_copy(update={"min_similarity": -1.0}),
    )
    yield llm, embedder
    reset_provider_cache()


@pytest.fixture()
def user_id() -> uuid.UUID:
    return auth_service.register(f"st{uuid.uuid4().hex[:8]}@test.com", "Study2026").id


@pytest.fixture()
def ready_doc(user_id: uuid.UUID) -> uuid.UUID:
    doc = document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert doc.status == "ready"
    return doc.id


def _consume(stream) -> list[str]:
    """Fully consume the ask_stream iterator into a list of deltas."""
    return list(stream)


# --------------------------------------------------------------------------- #
# Happy path: deltas == persisted exchange (FR-CHAT-3/9)
# --------------------------------------------------------------------------- #
def test_stream_deltas_match_persisted_answer_with_sources(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    llm, _ = fake_stream_ai
    session = chat_service.get_or_create_session(user_id, ready_doc)
    deltas = _consume(
        chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())
    )
    assert deltas == llm.deltas, "every streamed delta must reach the caller"
    assert llm.stream_calls, "the streaming provider must be used"

    history = chat_service.history(user_id, session.id)
    assert [t.role for t in history] == ["user", "assistant"]
    assert history[1].content == "".join(deltas), "persisted answer == joined deltas"
    assert history[1].sources, "grounded streamed answers carry sources (FR-CHAT-3)"


def test_stream_second_turn_rewrites_then_streams(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    """Follow-up turns rewrite via generate() before streaming (FR-CHAT-2)."""
    llm, _ = fake_stream_ai
    session = chat_service.get_or_create_session(user_id, ready_doc)
    chat_service.ask(user_id, session.id, "What is photosynthesis?", Style())
    deltas = _consume(
        chat_service.ask_stream(user_id, session.id, "Tell me more about it", Style())
    )
    assert deltas == llm.deltas
    assert llm.generate_calls, "the follow-up must be rewritten to a standalone query"
    assert len(chat_service.history(user_id, session.id)) == 4  # 2 turns persisted


# --------------------------------------------------------------------------- #
# Eager setup: errors raise BEFORE an iterator exists (FR-CHAT-8, §17, §18.5)
# --------------------------------------------------------------------------- #
def test_prep_error_raises_on_call_not_on_iteration(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai, monkeypatch
) -> None:
    """A retrieval/provider failure raises at ask_stream() call time.

    The UI opens no assistant bubble when the call itself raises, so a failed
    ask can never leave an empty container behind (the §18.5 QA regression).
    """

    def _boom(*_args, **_kwargs):
        raise AIUnavailableError()

    monkeypatch.setattr("app.services.chat_service.retrieve", _boom)
    session = chat_service.get_or_create_session(user_id, ready_doc)
    with pytest.raises(AIUnavailableError) as exc:
        chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())
    assert str(exc.value) == "Couldn't reach the AI service. Check your connection and try again."
    # Nothing was persisted — the failure happened before generation.
    assert chat_service.history(user_id, session.id) == []


def test_foreign_session_raises_eagerly(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    other = auth_service.register(f"o{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    their_doc = document_service.ingest_pdf(
        other.id, "t.pdf", pdf_factory.one_page_pdf("text " * 60)
    )
    their_session = chat_service.get_or_create_session(other.id, their_doc.id)
    with pytest.raises(NotFoundError):
        chat_service.ask_stream(user_id, their_session.id, "hello?", Style())


def test_empty_question_raises_eagerly(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    session = chat_service.get_or_create_session(user_id, ready_doc)
    with pytest.raises(InputTooLongError):
        chat_service.ask_stream(user_id, session.id, "   ", Style())
    with pytest.raises(InputTooLongError):
        chat_service.ask_stream(user_id, session.id, "x" * 2001, Style())


# --------------------------------------------------------------------------- #
# Mid-stream failure: partial text may have flowed, but nothing is saved
# --------------------------------------------------------------------------- #
def test_mid_stream_failure_persists_nothing(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    llm, _ = fake_stream_ai
    llm.deltas = ["Plants make ", "food using ", "sunlight. [p.1]"]
    llm.fail_after = 1  # raise after the first delta was yielded
    session = chat_service.get_or_create_session(user_id, ready_doc)
    stream = chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())

    seen: list[str] = []
    with pytest.raises(AIUnavailableError) as exc:
        for delta in stream:
            seen.append(delta)
    assert seen == ["Plants make "], "deltas before the failure did reach the caller"
    assert str(exc.value) == "Couldn't reach the AI service. Check your connection and try again."
    # FR-CHAT-8: a failed generation is never persisted — not even partially.
    assert chat_service.history(user_id, session.id) == []


def test_empty_stream_raises_empty_response_and_persists_nothing(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    llm, _ = fake_stream_ai
    llm.deltas = []  # provider connected but produced no text
    session = chat_service.get_or_create_session(user_id, ready_doc)
    stream = chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())
    with pytest.raises(EmptyAIResponseError) as exc:
        _consume(stream)
    assert str(exc.value) == "The AI returned an empty answer. Please try again."
    assert chat_service.history(user_id, session.id) == []


# --------------------------------------------------------------------------- #
# Fallbacks and special paths
# --------------------------------------------------------------------------- #
def test_non_streaming_provider_falls_back_to_single_delta(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai, monkeypatch
) -> None:
    """A provider without stream() still answers — one delta, persisted once."""
    plain = FakeLLM(reply="Plants make food using sunlight. [p.1]")
    monkeypatch.setattr("app.services.chat_service.get_llm", lambda: plain)
    session = chat_service.get_or_create_session(user_id, ready_doc)
    deltas = _consume(
        chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())
    )
    assert deltas == ["Plants make food using sunlight. [p.1]"]
    history = chat_service.history(user_id, session.id)
    assert [t.role for t in history] == ["user", "assistant"]
    assert history[1].content == deltas[0]


def test_greeting_streams_locally_without_llm(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    llm, _ = fake_stream_ai
    session = chat_service.get_or_create_session(user_id, ready_doc)
    deltas = _consume(chat_service.ask_stream(user_id, session.id, "hi", Style()))
    assert len(deltas) == 1 and "ParhoAI" in deltas[0]
    assert llm.stream_calls == [] and llm.generate_calls == [], "greetings skip the LLM"
    assert [t.role for t in chat_service.history(user_id, session.id)] == ["user", "assistant"]


def test_not_found_gate_streams_template_single_delta(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai, monkeypatch
) -> None:
    """FR-CHAT-4: below-gate retrieval → template, no answer generation."""
    llm, _ = fake_stream_ai
    monkeypatch.setattr("app.services.chat_service.retrieve", lambda *a, **k: [])
    session = chat_service.get_or_create_session(user_id, ready_doc)
    deltas = _consume(
        chat_service.ask_stream(user_id, session.id, "What is quantum teleportation?", Style())
    )
    assert len(deltas) == 1
    assert "couldn't find this in your document" in deltas[0].lower()
    assert llm.stream_calls == [] and llm.generate_calls == []
    history = chat_service.history(user_id, session.id)
    assert history[1].sources == []


def test_not_found_token_from_stream_persists_not_found(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    """The model's NOT_FOUND token becomes the template, never general knowledge."""
    llm, _ = fake_stream_ai
    llm.deltas = ["**NOT_FOUND**"]
    session = chat_service.get_or_create_session(user_id, ready_doc)
    deltas = _consume(
        chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())
    )
    assert deltas == ["**NOT_FOUND**"]
    history = chat_service.history(user_id, session.id)
    assert "couldn't find this in your document" in history[1].content.lower()
    assert history[1].sources == []


def test_invalid_citation_stream_retries_once_non_streaming(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    """§13.6 item 3: a streamed answer without citations is retried once.

    The retry runs non-streaming; its valid answer is what gets persisted.
    """
    llm, _ = fake_stream_ai
    llm.deltas = ["Plants need water and light to grow."]  # no [p.N] markers
    llm.reply = "Plants make food using sunlight. [p.1]"
    session = chat_service.get_or_create_session(user_id, ready_doc)
    deltas = _consume(chat_service.ask_stream(user_id, session.id, "How do plants grow?", Style()))
    assert deltas == ["Plants need water and light to grow."], "the stream itself is untouched"
    assert len(llm.generate_calls) == 1, "exactly one non-streaming retry"
    history = chat_service.history(user_id, session.id)
    assert history[1].content == "Plants make food using sunlight. [p.1]"
    assert history[1].sources, "the retried answer still carries sources"


def test_stream_failure_then_error_maps_to_verbatim_section_17_message(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_stream_ai
) -> None:
    """Mid-stream provider failure surfaces the verbatim §17 message."""
    llm, _ = fake_stream_ai
    llm.fail_after = 0  # fail before any delta
    session = chat_service.get_or_create_session(user_id, ready_doc)
    stream = chat_service.ask_stream(user_id, session.id, "What is photosynthesis?", Style())
    with pytest.raises(AIUnavailableError) as exc:
        _consume(stream)
    assert str(exc.value) == "Couldn't reach the AI service. Check your connection and try again."
    assert chat_service.history(user_id, session.id) == []
