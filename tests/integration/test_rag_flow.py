"""Integration: ingestion → retrieval → chat with fake providers (PRD §18.2).

Uses the real SQLite test DB, real chunker, and deterministic fake AI
providers — fakes exist ONLY in tests (PRD rule 5).
"""

from __future__ import annotations

import uuid

import pytest

from app.ai.factory import reset_provider_cache
from app.core.errors import (
    DuplicateDocumentError,
    NotFoundError,
    QuotaExceededError,
    ScannedPdfError,
    UnsupportedFileError,
)
from app.core.types import Style
from app.db.engine import session_scope
from app.db.repositories import chunks as chunks_repo
from app.db.repositories import documents as docs_repo
from app.services import chat_service, document_service
from tests.conftest import FakeEmbedder, FakeLLM
from tests.fixtures import pdf_factory


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    """Route the provider factory to deterministic fakes (tests only)."""
    llm = FakeLLM(reply="Plants make food using sunlight. [p.1]")
    embedder = FakeEmbedder()
    monkeypatch.setattr("app.ai.factory.get_llm", lambda: llm)
    monkeypatch.setattr("app.ai.factory.get_embedder", lambda: embedder)
    # chat_service/summary_service import these names directly — patch there too.
    monkeypatch.setattr("app.services.chat_service.get_llm", lambda: llm)
    monkeypatch.setattr("app.services.chat_service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.services.document_service.get_embedder", lambda: embedder)
    reset_provider_cache()
    # Hash-based fake embeddings are not semantic, so cosine scores are random:
    # open the relevance gate for flow tests (the gate itself is covered by the
    # forced-empty retrieval test below).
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
    """A registered user for isolation tests."""
    from app.services import auth_service

    user = auth_service.register(f"u{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    return user.id


@pytest.fixture()
def ready_doc(user_id: uuid.UUID) -> uuid.UUID:
    """A ready, indexed document (3-page text PDF)."""
    doc = document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert doc.status == "ready"
    return doc.id


# --------------------------------------------------------------------------- #
# AC-DOC-1/2: ingestion happy path + rejections
# --------------------------------------------------------------------------- #
def test_ingest_valid_pdf_reaches_ready(user_id: uuid.UUID) -> None:
    doc = document_service.ingest_pdf(user_id, "notes.pdf", pdf_factory.text_pdf())
    assert doc.status == "ready"
    assert doc.page_count == 3
    assert doc.char_count and doc.char_count > 100
    with session_scope() as session:
        rows = chunks_repo.get_all_for_document(session, doc.id)
    assert len(rows) > 0
    assert all(r.page_start >= 1 and r.page_end >= r.page_start for r in rows)
    assert all(len(r.embedding) > 0 for r in rows)


def test_ingest_rejects_non_pdf(user_id: uuid.UUID) -> None:
    with pytest.raises(UnsupportedFileError):
        document_service.ingest_pdf(user_id, "fake.pdf", pdf_factory.not_a_pdf())


def test_ingest_rejects_scanned(user_id: uuid.UUID) -> None:
    with pytest.raises(ScannedPdfError):
        document_service.ingest_pdf(user_id, "scan.pdf", pdf_factory.scanned_pdf())
    # No 'ready' document left behind (AC-DOC-2).
    docs = document_service.list_documents(user_id)
    assert all(d.status != "ready" for d in docs)
    assert any(d.status == "failed" for d in docs)


def test_duplicate_upload_not_indexed_twice(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    with pytest.raises(DuplicateDocumentError) as exc:
        document_service.ingest_pdf(user_id, "notes-again.pdf", pdf_factory.text_pdf())
    assert exc.value.existing_document_id == str(ready_doc)
    assert len(document_service.list_documents(user_id)) == 1


def test_document_quota(user_id: uuid.UUID) -> None:
    from app.core.config import get_settings

    limit = get_settings().max_docs_per_user
    for i in range(limit):
        document_service.ingest_pdf(
            user_id, f"doc{i}.pdf", pdf_factory.one_page_pdf(f"content {i} " * 30)
        )
    with pytest.raises(QuotaExceededError):
        document_service.ingest_pdf(
            user_id, "extra.pdf", pdf_factory.one_page_pdf("more content " * 30)
        )


def test_delete_document_cascades(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    """AC-DOC-4: deleting removes chunks (and chats/quizzes via FK cascade)."""
    with session_scope() as session:
        assert docs_repo.count_chunks(session, ready_doc) > 0
    document_service.delete_document(user_id, ready_doc)
    with session_scope() as session:
        assert docs_repo.count_chunks(session, ready_doc) == 0
        assert docs_repo.get_by_id(session, user_id, ready_doc) is None


# --------------------------------------------------------------------------- #
# Isolation (AC-AUTH-5 / SEC-6): foreign ids look like missing rows
# --------------------------------------------------------------------------- #
def test_foreign_document_is_not_found(user_id: uuid.UUID) -> None:
    from app.services import auth_service

    other = auth_service.register(f"o{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    doc = document_service.ingest_pdf(
        other.id, "their.pdf", pdf_factory.one_page_pdf("their text " * 30)
    )
    with pytest.raises(NotFoundError):
        document_service.get_document(user_id, doc.id)
    with pytest.raises(NotFoundError):
        document_service.delete_document(user_id, doc.id)


def test_foreign_chat_session_is_not_found(user_id: uuid.UUID, ready_doc: uuid.UUID) -> None:
    from app.services import auth_service

    other = auth_service.register(f"o{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    their_doc = document_service.ingest_pdf(
        other.id, "t.pdf", pdf_factory.one_page_pdf("text " * 60)
    )
    their_session = chat_service.get_or_create_session(other.id, their_doc.id)
    with pytest.raises(NotFoundError):
        chat_service.history(user_id, their_session.id)
    with pytest.raises(NotFoundError):
        chat_service.clear(user_id, their_session.id)
    with pytest.raises(NotFoundError):
        chat_service.ask(user_id, their_session.id, "hello?", Style())


# --------------------------------------------------------------------------- #
# Chat RAG flow (FR-CHAT-2..8)
# --------------------------------------------------------------------------- #
def test_ask_returns_grounded_answer_with_sources(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    answer = chat_service.ask(user_id, session_row.id, "What is photosynthesis?", Style())
    assert answer.found is True
    assert answer.sources, "grounded answers must carry sources"
    assert all(1 <= s.page <= 3 for s in answer.sources)


def test_not_found_gate_returns_template(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai, monkeypatch
) -> None:
    """FR-CHAT-4: below-threshold retrieval → not-found, no LLM answer call."""
    llm, _ = fake_ai
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    # Force the retrieval gate to reject everything.
    monkeypatch.setattr("app.services.chat_service.retrieve", lambda *a, **k: [])
    answer = chat_service.ask(user_id, session_row.id, "What is quantum teleportation?", Style())
    assert answer.found is False
    assert "couldn't find this in your document" in answer.text.lower()
    # No answer generation happened (only possible rewrite call on later turns).
    assert all("teleportation" not in c["prompt"] for c in llm.calls)


def test_llm_not_found_token_marks_answer_not_found(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    """FR-CHAT-4 defence-in-depth: retrieval passes, model declines.

    The NOT_FOUND token must yield the template with ``found=False`` and NO
    sources — never a "found" answer carrying citations (the contract in
    ``ChatAnswer.found``), including in the persisted turn.
    """
    llm, _ = fake_ai
    llm.reply = "**NOT_FOUND**"  # retrieval gate stays open; the LLM declines.
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    answer = chat_service.ask(user_id, session_row.id, "What is quantum teleportation?", Style())
    assert answer.found is False, answer.text
    assert "couldn't find this in your document" in answer.text.lower()
    assert answer.sources == []
    turns = chat_service.history(user_id, session_row.id)
    assistant = [t for t in turns if t.role == "assistant"]
    assert assistant and assistant[-1].sources == []


def test_roman_urdu_not_found_template(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai, monkeypatch
) -> None:
    monkeypatch.setattr("app.services.chat_service.retrieve", lambda *a, **k: [])
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    answer = chat_service.ask(
        user_id, session_row.id, "unknown thing", Style(language="roman_urdu")
    )
    assert "aapke document mein" in answer.text


def test_greeting_handled_locally_without_llm(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    llm, _ = fake_ai
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    answer = chat_service.ask(user_id, session_row.id, "hi", Style())
    assert "ParhoAI" in answer.text
    assert llm.calls == [], "greetings must not call the LLM"


def test_failed_generation_is_not_persisted(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai, monkeypatch
) -> None:
    """AC-CHAT-7: AI failure → safe error, no assistant message saved."""
    llm, _ = fake_ai
    llm.fail = RuntimeError("boom")
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    with pytest.raises(RuntimeError):
        chat_service.ask(user_id, session_row.id, "Explain ecology please", Style())
    history = chat_service.history(user_id, session_row.id)
    assert all(t.role != "assistant" for t in history)


def test_question_too_long_rejected(user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai) -> None:
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    from app.core.errors import InputTooLongError

    with pytest.raises(InputTooLongError):
        chat_service.ask(user_id, session_row.id, "x" * 2001, Style())


def test_clear_conversation_removes_messages(
    user_id: uuid.UUID, ready_doc: uuid.UUID, fake_ai
) -> None:
    session_row = chat_service.get_or_create_session(user_id, ready_doc)
    chat_service.ask(user_id, session_row.id, "hello", Style())
    assert len(chat_service.history(user_id, session_row.id)) == 2
    removed = chat_service.clear(user_id, session_row.id)
    assert removed == 2
    assert chat_service.history(user_id, session_row.id) == []
