"""Document ingestion pipeline (PRD §8.2, §10.2).

Flow: validate → hash/dedup → quota → create row (extracting) → extract →
page/text checks → clean + chunk → index (embedding batches) → ready.
On any failure the row is marked ``failed`` with a safe message (§17).
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable

from app.ai.factory import get_embedder
from app.ai.rag.chunker import Chunk as ChunkData
from app.ai.rag.chunker import chunk_document
from app.core.config import get_settings
from app.core.errors import (
    CorruptPdfError,
    DocumentNotReadyError,
    DuplicateDocumentError,
    EmbeddingError,
    NotFoundError,
    ParhoError,
    QuotaExceededError,
)
from app.core.logging import get_logger
from app.core.types import DocumentStatus
from app.db.engine import session_scope
from app.db.models import Chunk, Document
from app.db.repositories import chunks as chunks_repo
from app.db.repositories import documents as docs_repo
from app.pdf.cleaner import clean_pages
from app.pdf.extractor import extract_pages
from app.pdf.validators import (
    validate_page_count,
    validate_text_presence,
    validate_upload,
)

log = get_logger(__name__)

#: Progress callback signature: (stage, detail) where stage is a label.
ProgressCallback = Callable[[str, str], None]


def _noop(_stage: str, _detail: str) -> None:
    """Default progress callback (no UI attached)."""


def ingest_pdf(
    user_id: uuid.UUID,
    filename: str,
    data: bytes,
    progress_cb: ProgressCallback | None = None,
) -> Document:
    """Validate, extract, chunk and index one PDF (FR-DOC-1..7).

    Raises the specific §17 error types; on mid-pipeline failure the document
    row is left in ``failed`` state with an error message (never ``ready``).
    """
    settings = get_settings()
    cb = progress_cb or _noop

    # ---- 1. Pre-parse validation (extension, magic bytes, size) ----
    cb("validating", "Checking file…")
    validate_upload(filename, data)

    file_hash = hashlib.sha256(data).hexdigest()

    with session_scope() as session:
        # ---- 2. Duplicate check (FR-DOC-7) ----
        existing = docs_repo.find_by_hash(session, user_id, file_hash)
        if existing is not None:
            raise DuplicateDocumentError(existing_document_id=str(existing.id))

        # ---- 3. Quota check (FR-DOC-2) ----
        if docs_repo.count_documents(session, user_id) >= settings.max_docs_per_user:
            raise QuotaExceededError(
                f"You've reached the limit of {settings.max_docs_per_user} documents. "
                "Delete one to add another."
            )

        # ---- 4. Create row: extracting ----
        document = Document(
            user_id=user_id,
            filename=_safe_name(filename),
            file_hash=file_hash,
            size_bytes=len(data),
            status=DocumentStatus.EXTRACTING.value,
        )
        docs_repo.create(session, document)
        doc_id = document.id

    try:
        return _process(user_id, doc_id, data, cb)
    except ParhoError as exc:
        _mark_failed(doc_id, exc.user_message)
        raise
    except Exception as exc:  # noqa: BLE001 - unexpected → safe message + log
        log.exception("unexpected ingestion failure")
        _mark_failed(doc_id, "Processing failed unexpectedly. Please try again.")
        raise ParhoError("Processing failed unexpectedly. Please try again.") from exc


def _safe_name(filename: str) -> str:
    """Sanitise the display filename (SEC-3)."""
    from app.core.security import sanitize_filename

    return sanitize_filename(filename)


def _embedder_label(embedder: object) -> str:
    """Label stored on the document so vector spaces can be compared later.

    Format ``provider:model`` (e.g. ``gemini:gemini-embedding-001``). If the
    configured model changes later, the app can detect the mismatch instead of
    mixing incompatible vector spaces (PRD §13.1).
    """
    model = getattr(embedder, "model", None) or getattr(embedder, "model_name", None) or "default"
    return f"{getattr(embedder, 'name', 'unknown')}:{model}"


def _process(user_id: uuid.UUID, doc_id: uuid.UUID, data: bytes, cb: ProgressCallback) -> Document:
    """Extraction + validation + chunking + embedding for one document."""
    cb("extracting", "Reading pages…")
    extracted = extract_pages(data)

    # Page cap (FR-DOC-2) — checked after parse since page count is known now.
    validate_page_count(extracted.page_count)

    cleaned = clean_pages(extracted.pages)
    pages_text = [(p.page_number, p.text) for p in cleaned]

    # Empty/scanned thresholds (§10.2)
    cb("validating", "Checking for readable text…")
    validate_text_presence([t for _, t in pages_text], image_page_count=extracted.image_page_count)

    # ---- Chunk (page-aware, §13.3) ----
    cb("indexing", "Splitting into chunks…")
    chunk_specs: list[ChunkData] = chunk_document(pages_text)
    if not chunk_specs:
        raise ParhoError("This PDF has no readable text.")

    # ---- Embed in batches (§12.4) ----
    settings_embed = get_embedder()
    cb("indexing", f"Embedding {len(chunk_specs)} chunks…")

    vectors: list[list[float]] = []
    total = len(chunk_specs)
    batch_size = 40
    try:
        for start in range(0, total, batch_size):
            batch = chunk_specs[start : start + batch_size]
            vectors.extend(settings_embed.embed_documents([c.text for c in batch]))
            cb("indexing", f"Embedded {min(start + batch_size, total)}/{total} chunks…")
    except ParhoError:
        raise
    except Exception as exc:  # noqa: BLE001 - network/SDK failure during indexing
        log.warning("embedding failed mid-index: %s", type(exc).__name__)
        raise EmbeddingError() from exc

    if len(vectors) != total:
        raise EmbeddingError("Indexing failed. Press Retry.")

    # ---- Persist chunks + mark ready ----
    with session_scope() as session:
        rows = [
            Chunk(
                document_id=doc_id,
                chunk_index=spec.chunk_index,
                page_start=spec.page_start,
                page_end=spec.page_end,
                text=spec.text,
                char_count=spec.char_count,
                embedding=chunks_repo.vector_to_bytes(vec),
            )
            for spec, vec in zip(chunk_specs, vectors, strict=True)
        ]
        chunks_repo.add_chunks(session, doc_id, rows)
        document = docs_repo.get_by_id(session, user_id, doc_id)
        assert document is not None
        docs_repo.update_status(
            session,
            document,
            DocumentStatus.READY.value,
            page_count=extracted.page_count,
            char_count=sum(len(t) for _, t in pages_text),
            embedding_model=_embedder_label(settings_embed),
            embedding_dim=settings_embed.dimensions,
        )
        session.flush()
        return document


def _mark_failed(doc_id: uuid.UUID, message: str) -> None:
    """Set status=failed with a safe message (FR-DOC-6, §17)."""
    try:
        with session_scope() as session:
            document = session.get(Document, doc_id)
            if document is not None:
                docs_repo.update_status(
                    session, document, DocumentStatus.FAILED.value, error_message=message[:300]
                )
    except Exception:  # noqa: BLE001 - never mask the original error
        log.exception("could not mark document failed")


# --------------------------------------------------------------------------- #
# Read / delete / retry (PRD §15 document_service)
# --------------------------------------------------------------------------- #
def list_documents(user_id: uuid.UUID) -> list[Document]:
    """All documents for the authenticated user, newest first."""
    with session_scope() as session:
        return docs_repo.list_documents(session, user_id)


def get_document(user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    """Fetch one document; raises NotFoundError for foreign ids (SEC-6)."""
    with session_scope() as session:
        document = docs_repo.get_by_id(session, user_id, document_id)
        if document is None:
            raise NotFoundError()
        return document


def count_documents(user_id: uuid.UUID) -> int:
    """Number of documents owned by the user (Settings "data & usage")."""
    with session_scope() as session:
        return docs_repo.count_documents(session, user_id)


def delete_document(user_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Delete a document; derived data cascades (FR-DOC-8)."""
    with session_scope() as session:
        if not docs_repo.delete(session, user_id, document_id):
            raise NotFoundError()


def delete_all_documents(user_id: uuid.UUID) -> int:
    """Delete every document the user owns (Settings "delete all"). Returns count."""
    deleted = 0
    with session_scope() as session:
        for doc in docs_repo.list_documents(session, user_id):
            if docs_repo.delete(session, user_id, doc.id):
                deleted += 1
    return deleted


def reindex_document(
    user_id: uuid.UUID, document_id: uuid.UUID, progress_cb: ProgressCallback | None = None
) -> Document:
    """Retry indexing for a failed document (§17 embedding failure recovery).

    The original PDF bytes are not kept (FR-DOC-9), so re-indexing requires
    re-upload; this function therefore only clears a stale failed state when
    no chunks exist — the UI directs the user to re-upload.
    """
    document = get_document(user_id, document_id)
    if document.status == DocumentStatus.READY.value:
        return document
    raise DocumentNotReadyError(
        "The original file is not stored, so please upload the PDF again to index it."
    )


def document_ready(user_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    """True when the document can be used for chat/quizzes."""
    with session_scope() as session:
        document = docs_repo.get_by_id(session, user_id, document_id)
        return document is not None and document.status == DocumentStatus.READY.value


def require_ready(user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    """Fetch a document and assert it is ready (raises otherwise)."""
    document = get_document(user_id, document_id)
    if document.status != DocumentStatus.READY.value:
        raise DocumentNotReadyError(
            document.error_message or "This document is still being processed."
        )
    return document


def ingest_for_tests(user_id: uuid.UUID, filename: str, data: bytes) -> Document:
    """Alias used by integration tests (same behaviour, no UI callback)."""
    return ingest_pdf(user_id, filename, data)


__all__ = [
    "ingest_pdf",
    "list_documents",
    "get_document",
    "delete_document",
    "reindex_document",
    "document_ready",
    "require_ready",
    "CorruptPdfError",
]
