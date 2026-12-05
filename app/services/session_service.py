"""Persistent-login sessions (PRD §10.1 item 5, milestone M10).

Server-side sessions backing the "stay logged in for 7 days" stretch feature:

- :func:`create_session` mints an opaque 256-bit token with ``secrets`` and
  stores **only its SHA-256 hash** — the raw token leaves the server
  exclusively inside the browser cookie, so no signing key or homemade
  crypto is involved (PRD §10.1: "Do not implement homemade crypto").
- :func:`resolve_session` maps a presented token back to the owning user,
  refusing unknown or expired tokens and pruning the expired row.
- :func:`revoke_session` is the server half of logout (FR-AUTH-5).

All DB access goes through the sessions repository; the service owns the
transaction. Failures here never block the session-state login — the UI
treats this feature as best-effort (M10 is explicitly stretch scope).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.engine import session_scope
from app.db.models import User
from app.db.repositories import sessions as sessions_repo

log = get_logger(__name__)

#: Raw token entropy: 32 CSPRNG bytes → 43 URL-safe base64 characters.
TOKEN_BYTES = 32


def _hash_token(token: str) -> str:
    """SHA-256 hex digest of a browser token (what the database stores)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: uuid.UUID) -> str:
    """Issue a fresh persistent-login token for ``user_id``.

    Returns the raw token for the cookie; only its hash is persisted.
    """
    token = secrets.token_urlsafe(TOKEN_BYTES)
    ttl_days = get_settings().session_ttl_days
    now = datetime.now(UTC)
    with session_scope() as session:
        # Opportunistic cleanup keeps the table bounded (§8.8/SEC hygiene).
        sessions_repo.delete_expired(session, now)
        sessions_repo.create(session, user_id, _hash_token(token), now + timedelta(days=ttl_days))
    log.info("persistent session created")  # no PII / no token (NFR-10, SEC-2)
    return token


def resolve_session(token: str | None) -> User | None:
    """Return the user behind a valid, unexpired token — else ``None``.

    An expired row is deleted as part of the lookup so stale sessions never
    linger past their 7-day lifetime.
    """
    if not token:
        return None
    token_hash = _hash_token(token)
    with session_scope() as session:
        row = sessions_repo.get_active(session, token_hash, datetime.now(UTC))
        if row is None:
            # Unknown token, or an expired one — remove it if it existed.
            sessions_repo.delete_by_hash(session, token_hash)
            return None
        user = session.get(User, row.user_id)
        if user is None:  # pragma: no cover - cascade normally removes the row
            sessions_repo.delete_by_hash(session, token_hash)
            return None
    log.info("persistent session resolved")
    return user


def revoke_session(token: str | None) -> None:
    """Delete the session row for ``token`` (no-op when absent/expired)."""
    if not token:
        return
    with session_scope() as session:
        sessions_repo.delete_by_hash(session, _hash_token(token))
    log.info("persistent session revoked")
