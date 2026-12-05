"""Document repository — all queries scoped by ``user_id`` (SEC-6)."""

from __future__ import annotations

import uuid
from typing import Any, cast

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.db.models import Chunk, Document


def create(session: Session, document: Document) -> Document:
    """Insert a new document row (status set by the caller)."""
    session.add(document)
    session.flush()
    return document


def get_by_id(session: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> Document | None:
    """Fetch one document; returns None for foreign ids (SEC-6 → NotFound)."""
    return session.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )


def list_documents(session: Session, user_id: uuid.UUID) -> list[Document]:
    """All documents for a user, newest first."""
    return list(
        session.scalars(
            select(Document).where(Document.user_id == user_id).order_by(Document.created_at.desc())
        ).all()
    )


def find_by_hash(session: Session, user_id: uuid.UUID, file_hash: str) -> Document | None:
    """Duplicate detection: same user + same SHA-256 (FR-DOC-7)."""
    return session.scalar(
        select(Document).where(Document.user_id == user_id, Document.file_hash == file_hash)
    )


def count_documents(session: Session, user_id: uuid.UUID) -> int:
    """Document quota check (FR-DOC-2)."""
    return (
        session.scalar(
            select(func.count()).select_from(Document).where(Document.user_id == user_id)
        )
        or 0
    )


def update_status(
    session: Session,
    document: Document,
    status: str,
    *,
    error_message: str | None = None,
    page_count: int | None = None,
    char_count: int | None = None,
    embedding_model: str | None = None,
    embedding_dim: int | None = None,
) -> Document:
    """Move a document through the processing pipeline (FR-DOC-6)."""
    document.status = status
    document.error_message = error_message
    if page_count is not None:
        document.page_count = page_count
    if char_count is not None:
        document.char_count = char_count
    if embedding_model is not None:
        document.embedding_model = embedding_model
    if embedding_dim is not None:
        document.embedding_dim = embedding_dim
    session.flush()
    return document


def delete(session: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    """Delete a document; chunks/messages/etc. cascade (FR-DOC-8).

    Returns True if a row was deleted.
    """
    result = session.execute(
        sa_delete(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    session.flush()
    # session.execute() is typed Result; DELETE returns CursorResult (has rowcount).
    return cast("CursorResult[Any]", result).rowcount > 0


def count_chunks(session: Session, document_id: uuid.UUID) -> int:
    """Number of indexed chunks for a document."""
    return (
        session.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.document_id == document_id)
        )
        or 0
    )
