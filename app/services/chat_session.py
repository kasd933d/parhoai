"""Chat session persistence: ownership checks and message turns (FR-CHAT-1/7).

Split from :mod:`app.services.chat_service` to satisfy the NFR-7 module-size
guideline (≤ ~300 lines). This module owns session CRUD and the atomic
user+assistant turn writer; the orchestration entry points (``ask`` /
``ask_stream``) stay in ``chat_service``.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel

from app.core.errors import NotFoundError
from app.core.types import Style
from app.db.engine import session_scope
from app.db.models import ChatSession
from app.db.repositories import chat as chat_repo


class ChatTurn(BaseModel):
    """One persisted message pair for rendering."""

    role: str
    content: str
    style: str | None = None
    sources: list[dict] = []


# --------------------------------------------------------------------------- #
# Session management (FR-CHAT-1)
# --------------------------------------------------------------------------- #
def get_or_create_session(user_id: uuid.UUID, document_id: uuid.UUID) -> ChatSession:
    """Return the latest session for this user+document, creating one if needed."""
    from app.services.document_service import require_ready

    require_ready(user_id, document_id)  # ownership + readiness in one check
    with session_scope() as session:
        existing = chat_repo.latest_session_for_document(session, user_id, document_id)
        if existing is not None:
            return existing
        return chat_repo.create_session(session, user_id, document_id)


def history(user_id: uuid.UUID, session_id: uuid.UUID) -> list[ChatTurn]:
    """Full message history after verifying session ownership (SEC-6)."""
    with session_scope() as session:
        _require_session(session, user_id, session_id)
        rows = chat_repo.list_messages(session, session_id)
        return [
            ChatTurn(role=m.role, content=m.content, style=m.style, sources=m.sources or [])
            for m in rows
        ]


def clear(user_id: uuid.UUID, session_id: uuid.UUID) -> int:
    """Delete all messages of a session after ownership check (FR-CHAT-7)."""
    with session_scope() as session:
        _require_session(session, user_id, session_id)
        return chat_repo.clear_messages(session, session_id)


def _require_session(session, user_id: uuid.UUID, session_id: uuid.UUID) -> ChatSession:
    """Fetch a session or raise NotFoundError (foreign id looks like missing)."""
    row = chat_repo.get_session(session, user_id, session_id)
    if row is None:
        raise NotFoundError()
    return row


def _save_turn(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    question: str,
    answer_text: str,
    style: Style,
    *,
    found: bool,
    sources: list[dict] | None = None,
) -> ChatTurn:
    """Persist the user message and the assistant answer atomically."""
    with session_scope() as session:
        _require_session(session, user_id, session_id)  # ownership re-check
        chat_repo.add_message(session, session_id, "user", question)
        row = chat_repo.add_message(
            session,
            session_id,
            "assistant",
            answer_text,
            style=style.key(),
            sources=sources,
        )
        return ChatTurn(role=row.role, content=row.content, style=row.style, sources=sources or [])
