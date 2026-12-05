"""Persistent-login session repository (PRD §10.1 item 5, milestone M10).

Rows store only the SHA-256 hash of the browser token; queries are keyed by
that hash and scoped to the owning user through the parent relationship.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.db.models import UserSession


def create(
    session: Session, user_id: uuid.UUID, token_hash: str, expires_at: datetime
) -> UserSession:
    """Insert a session row (the service owns the transaction)."""
    row = UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    session.add(row)
    session.flush()  # obtain row.id without committing
    return row


def get_active(session: Session, token_hash: str, now: datetime) -> UserSession | None:
    """Fetch the unexpired session for a token hash, if it exists.

    ``now`` is compared in SQL so SQLite's naive-UTC storage and Postgres'
    timezone-aware storage behave identically (same pattern as
    ``users.count_recent_failures``).
    """
    return session.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_hash,
            UserSession.expires_at > now,
        )
    )


def get_by_hash(session: Session, token_hash: str) -> UserSession | None:
    """Fetch a session row regardless of expiry (tests / pruning)."""
    return session.scalar(select(UserSession).where(UserSession.token_hash == token_hash))


def delete_by_hash(session: Session, token_hash: str) -> None:
    """Revoke one session (logout, or an expired/unknown token being cleared)."""
    session.execute(delete(UserSession).where(UserSession.token_hash == token_hash))


def delete_expired(session: Session, now: datetime) -> int:
    """Drop every expired row; returns how many were removed."""
    result = session.execute(delete(UserSession).where(UserSession.expires_at <= now))
    # session.execute() is typed Result; DELETE returns CursorResult (has rowcount).
    return cast("CursorResult[Any]", result).rowcount or 0
