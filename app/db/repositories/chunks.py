"""Chunk repository: text + embeddings for retrieval (PRD §13.3, §14)."""

from __future__ import annotations

import uuid

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Chunk


def vector_to_bytes(vector: list[float] | np.ndarray) -> bytes:
    """L2-normalise then serialise to float32 little-endian bytes (PRD §14)."""
    arr = np.asarray(vector, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm > 0:
        arr = arr / norm
    return arr.tobytes()


def bytes_to_vector(blob: bytes) -> np.ndarray:
    """Deserialise a stored embedding back to a float32 vector."""
    return np.frombuffer(blob, dtype=np.float32)


def add_chunks(session: Session, document_id: uuid.UUID, chunks: list[Chunk]) -> None:
    """Bulk-insert chunks for a document."""
    session.add_all(chunks)
    session.flush()


def get_all_for_document(session: Session, document_id: uuid.UUID) -> list[Chunk]:
    """All chunks of a document ordered by index (retrieval loads these)."""
    return list(
        session.scalars(
            select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
        ).all()
    )


def has_embeddings(session: Session, document_id: uuid.UUID) -> bool:
    """True when at least one chunk exists (used to skip re-indexing)."""
    return (
        session.scalar(select(Chunk.id).where(Chunk.document_id == document_id).limit(1))
        is not None
    )


def delete_for_document(session: Session, document_id: uuid.UUID) -> None:
    """Remove all chunks of a document (re-index / cascade)."""
    session.execute(delete(Chunk).where(Chunk.document_id == document_id))
    session.flush()
