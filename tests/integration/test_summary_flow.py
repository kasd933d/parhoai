"""Integration: summaries + topics with fake providers (FR-SUM-1..5, FR-STUDY-1).

Covers the cache path, forced regeneration, the map-reduce path for large
documents, and topic JSON parsing/caching — the summary service previously
had no automated coverage.
"""

from __future__ import annotations

import json
import uuid

import pytest

from app.ai.factory import reset_provider_cache
from app.core.errors import NotFoundError
from app.core.types import SummaryLength, SummaryMode
from app.services import document_service, summary_service
from tests.conftest import FakeEmbedder, FakeLLM
from tests.fixtures import pdf_factory


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    """Route the provider factory to deterministic fakes (tests only)."""
    llm = FakeLLM(reply="Key idea: plants convert sunlight into chemical energy. [p.1]")
    embedder = FakeEmbedder()
    monkeypatch.setattr("app.services.summary_service.get_llm", lambda: llm)
    monkeypatch.setattr("app.services.document_service.get_embedder", lambda: embedder)
    reset_provider_cache()
    yield llm, embedder
    reset_provider_cache()


@pytest.fixture()
def user_id() -> uuid.UUID:
    from app.services import auth_service

    return auth_service.register(f"s{uuid.uuid4().hex[:8]}@test.com", "Study2026").id


@pytest.fixture()
def ready_doc(user_id: uuid.UUID) -> uuid.UUID:
    doc = document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert doc.status == "ready"
    return doc.id


def test_summarize_generates_then_uses_cache(user_id: uuid.UUID, ready_doc: uuid.UUID,
                                             fake_ai) -> None:
    llm, _ = fake_ai
    first = summary_service.summarize(user_id, ready_doc, SummaryMode.KEY_POINTS)
    assert first.from_cache is False
    assert first.content.startswith("Key idea:")
    assert len(llm.calls) == 1

    second = summary_service.summarize(user_id, ready_doc, SummaryMode.KEY_POINTS)
    assert second.from_cache is True
    assert second.content == first.content
    assert len(llm.calls) == 1  # cache hit — no extra LLM call


def test_summarize_force_bypasses_cache(user_id: uuid.UUID, ready_doc: uuid.UUID,
                                        fake_ai) -> None:
    llm, _ = fake_ai
    summary_service.summarize(user_id, ready_doc, SummaryMode.SHORT)
    forced = summary_service.summarize(user_id, ready_doc, SummaryMode.SHORT, force=True)
    assert forced.from_cache is False
    assert len(llm.calls) == 2


def test_summarize_foreign_document_not_found(user_id: uuid.UUID) -> None:
    from app.services import auth_service

    other = auth_service.register(f"x{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    doc = document_service.ingest_pdf(
        other.id, "their.pdf", pdf_factory.one_page_pdf("their notes " * 40)
    )
    with pytest.raises(NotFoundError):
        summary_service.summarize(user_id, doc.id, SummaryMode.DETAILED)


def test_large_document_uses_map_reduce(user_id: uuid.UUID, fake_ai) -> None:
    """AC-SUM-1: >24k chars → windowed map calls followed by one reduce call."""
    llm, _ = fake_ai
    doc = document_service.ingest_pdf(
        user_id, "big.pdf", pdf_factory.multi_page_pdf(page_count=40, words_per_page=150)
    )
    assert doc.status == "ready"
    result = summary_service.summarize(
        user_id, doc.id, SummaryMode.DETAILED, length=SummaryLength.LONG
    )
    assert result.content
    # Several map calls (windows are capped) + one reduce call.
    assert len(llm.calls) >= 3


def test_get_topics_parses_and_caches(user_id: uuid.UUID, ready_doc: uuid.UUID,
                                      fake_ai) -> None:
    llm, _ = fake_ai
    llm.reply = json.dumps(
        {
            "topics": [
                {"name": "Photosynthesis", "description": "How plants make food",
                 "page_start": 1, "page_end": 1, "importance": 5},
                {"name": "Photosynthesis", "page_start": 2},  # duplicate → dropped
                {"name": "Respiration", "page_start": 2, "page_end": 2, "importance": 4},
            ]
        }
    )
    topics = summary_service.get_topics(user_id, ready_doc)
    assert [t.name for t in topics] == ["Photosynthesis", "Respiration"]
    assert topics[0].importance == 5

    calls = len(llm.calls)
    again = summary_service.get_topics(user_id, ready_doc)
    assert [t.name for t in again] == ["Photosynthesis", "Respiration"]
    assert len(llm.calls) == calls  # cached — no extra LLM call
