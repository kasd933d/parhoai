"""Chat session & message repositories (PRD §8.3, §14).

Ownership rule: session queries always include ``user_id``; message queries are
only reachable after the parent session's ownership has been verified (§14).
"""

from __future__ import annotations

import uuid
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.db.models import ChatSession, Message


def create_session(
    session: Session, user_id: uuid.UUID, document_id: uuid.UUID, title: str | None = None
) -> ChatSession:
    """Create a chat session bound to one user + one document (FR-CHAT-1)."""
    row = ChatSession(user_id=user_id, document_id=document_id, title=title)
    session.add(row)
    session.flush()
    return row


def get_session(session: Session, user_id: uuid.UUID, session_id: uuid.UUID) -> ChatSession | None:
    """Fetch a chat session owned by ``user_id`` (None → NotFound upstream)."""
    return session.scalar(
        select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
    )


def latest_session_for_document(
    session: Session, user_id: uuid.UUID, document_id: uuid.UUID
) -> ChatSession | None:
    """Most recent session for a user+document (get_or_create, PRD §15)."""
    return session.scalar(
        select(ChatSession)
        .where(ChatSession.user_id == user_id, ChatSession.document_id == document_id)
        .order_by(ChatSession.created_at.desc())
        .limit(1)
    )


def add_message(
    session: Session,
    session_id: uuid.UUID,
    role: str,
    content: str,
    *,
    style: str | None = None,
    sources: list | None = None,
) -> Message:
    """Persist one chat message (FR-CHAT-7)."""
    row = Message(session_id=session_id, role=role, content=content, style=style, sources=sources)
    session.add(row)
    session.flush()
    return row


def list_messages(session: Session, session_id: uuid.UUID) -> list[Message]:
    """Full history of a session in chronological order."""
    return list(
        session.scalars(
            select(Message).where(Message.session_id == session_id).order_by(Message.created_at)
        ).all()
    )


def recent_messages(session: Session, session_id: uuid.UUID, limit: int) -> list[Message]:
    """Last N messages, oldest-first (FR-CHAT-5: N=6 for context)."""
    rows = list(
        session.scalars(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        ).all()
    )
    return list(reversed(rows))


def clear_messages(session: Session, session_id: uuid.UUID) -> int:
    """Delete all messages of a session (FR-CHAT-7). Returns count removed."""
    result = session.execute(delete(Message).where(Message.session_id == session_id))
    session.flush()
    # session.execute() is typed Result; DELETE returns CursorResult (has rowcount).
    return cast("CursorResult[Any]", result).rowcount or 0


def count_messages(session: Session, session_id: uuid.UUID) -> int:
    """Message count (used for session titles / empty-state checks)."""
    from sqlalchemy import func

    return (
        session.scalar(
            select(func.count()).select_from(Message).where(Message.session_id == session_id)
        )
        or 0
    )
