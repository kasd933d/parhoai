"""Unit: persistent-login sessions (PRD §10.1 item 5, milestone M10).

Covers the server half of the stretch feature: opaque token minting, hash-only
storage, 7-day expiry, revocation on logout, and cascade when the account is
deleted. The browser-cookie half is covered by tests/ui and tests/e2e.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.db.engine import session_scope
from app.db.models import UserSession
from app.db.repositories import sessions as sessions_repo
from app.services import auth_service, session_service


@pytest.fixture()
def user_id() -> uuid.UUID:
    return auth_service.register(f"sess{uuid.uuid4().hex[:8]}@test.com", "Study2026").id


def _row_for(token: str) -> UserSession | None:
    with session_scope() as session:
        return sessions_repo.get_by_hash(session, hashlib.sha256(token.encode()).hexdigest())


# --------------------------------------------------------------------------- #
# Token minting: opaque, hash-only storage
# --------------------------------------------------------------------------- #
def test_create_session_returns_urlsafe_opaque_token(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    assert len(token) >= 40, "token must carry real entropy (32 bytes urlsafe)"
    assert all(c.isalnum() or c in "-_" for c in token), "URL-safe encoding only"
    # A second issue must never repeat the first (CSPRNG, not a counter).
    assert session_service.create_session(user_id) != token


def test_database_stores_only_the_hash_never_the_token(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    row = _row_for(token)
    assert row is not None
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert len(row.token_hash) == 64  # sha256 hexdigest
    # The raw token appears nowhere in the row (SEC-2: no secrets at rest).
    stored = {str(row.id), row.token_hash, str(row.user_id)}
    assert token not in stored
    with session_scope() as session:
        rows = list(session.scalars(select(UserSession)).all())
    assert len(rows) == 1
    assert not any(
        token in value
        for r in rows
        for value in (str(r.id), r.token_hash, str(r.user_id), str(r.expires_at))
    )


# --------------------------------------------------------------------------- #
# Resolution
# --------------------------------------------------------------------------- #
def test_resolve_returns_the_owning_user(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    user = session_service.resolve_session(token)
    assert user is not None
    assert user.id == user_id


def test_resolve_rejects_missing_or_empty_tokens(user_id: uuid.UUID) -> None:
    session_service.create_session(user_id)
    assert session_service.resolve_session(None) is None
    assert session_service.resolve_session("") is None


def test_resolve_rejects_a_tampered_token(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    flipped = "A" if token[-1] != "A" else "B"
    assert session_service.resolve_session(token[:-1] + flipped) is None
    assert session_service.resolve_session(token + "x") is None
    # The genuine token still resolves — tampering only affects the copy.
    assert session_service.resolve_session(token) is not None


def test_resolve_distinguishes_between_users() -> None:
    alice = auth_service.register(f"a{uuid.uuid4().hex[:8]}@test.com", "Study2026").id
    bob = auth_service.register(f"b{uuid.uuid4().hex[:8]}@test.com", "Study2026").id
    alice_token = session_service.create_session(alice)
    bob_token = session_service.create_session(bob)
    assert session_service.resolve_session(alice_token).id == alice  # type: ignore[union-attr]
    assert session_service.resolve_session(bob_token).id == bob  # type: ignore[union-attr]


# --------------------------------------------------------------------------- #
# Expiry (7-day lifetime, PRD §10.1 item 5)
# --------------------------------------------------------------------------- #
def test_session_expires_after_the_configured_ttl(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    row = _row_for(token)
    assert row is not None
    ttl = timedelta(days=get_settings().session_ttl_days)
    # SQLite stores naive UTC; compare against naive-UTC now + TTL.
    expected = (datetime.now(UTC) + ttl).replace(tzinfo=None)
    assert abs((row.expires_at - expected).total_seconds()) < 10
    assert get_settings().session_ttl_days == 7, "PRD §10.1 specifies 7 days"


def test_expired_session_is_refused_and_pruned(user_id: uuid.UUID) -> None:
    stale_token = "expired-token-value"
    stale_hash = hashlib.sha256(stale_token.encode()).hexdigest()
    with session_scope() as session:
        sessions_repo.create(
            session,
            user_id,
            stale_hash,
            datetime.now(UTC) - timedelta(seconds=1),
        )
    assert session_service.resolve_session(stale_token) is None
    assert _row_for(stale_token) is None, "the expired row must be deleted"


def test_create_session_prunes_other_expired_rows(user_id: uuid.UUID) -> None:
    with session_scope() as session:
        sessions_repo.create(session, user_id, "b" * 64, datetime.now(UTC) - timedelta(days=1))
    session_service.create_session(user_id)
    with session_scope() as session:
        remaining = list(session.scalars(select(UserSession)).all())
    assert len(remaining) == 1, "expired rows are cleaned up on the next issue"
    assert remaining[0].token_hash != "b" * 64


# --------------------------------------------------------------------------- #
# Revocation (logout, FR-AUTH-5 server half)
# --------------------------------------------------------------------------- #
def test_revoke_session_blocks_later_resolution(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    assert session_service.resolve_session(token) is not None
    session_service.revoke_session(token)
    assert session_service.resolve_session(token) is None
    assert _row_for(token) is None


def test_revoke_with_no_token_is_a_no_op(user_id: uuid.UUID) -> None:
    token = session_service.create_session(user_id)
    session_service.revoke_session(None)
    assert session_service.resolve_session(token) is not None


def test_deleting_the_account_kills_its_sessions() -> None:
    user = auth_service.register(f"del{uuid.uuid4().hex[:8]}@test.com", "Study2026")
    token = session_service.create_session(user.id)
    auth_service.delete_account(user.id)
    assert session_service.resolve_session(token) is None, "FK cascade removes sessions"
