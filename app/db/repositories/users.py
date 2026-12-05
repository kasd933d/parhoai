"""User, settings and login-attempt repositories (PRD §14, §8.1)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import LoginAttempt, User, UserSettings, utcnow


def get_by_email(session: Session, email: str) -> User | None:
    """Look up a user by normalised email (case-insensitive via normalisation)."""
    return session.scalar(select(User).where(User.email == email))


def get_by_id(session: Session, user_id: uuid.UUID) -> User | None:
    """Fetch a user by id."""
    return session.scalar(select(User).where(User.id == user_id))


def email_exists(session: Session, email: str) -> bool:
    """True when the email is already registered (FR-AUTH-2)."""
    count = session.scalar(select(func.count()).select_from(User).where(User.email == email))
    return (count or 0) > 0


def create_user(
    session: Session, email: str, password_hash: str, display_name: str | None = None
) -> User:
    """Insert a new user plus their default settings row."""
    user = User(email=email, password_hash=password_hash, display_name=display_name)
    session.add(user)
    session.flush()  # obtain user.id without committing (service owns the transaction)
    session.add(UserSettings(user_id=user.id))
    return user


def record_login_success(session: Session, user: User) -> None:
    """Update ``last_login_at`` and append a successful login attempt (FR-AUTH-7)."""
    user.last_login_at = utcnow()
    session.add(LoginAttempt(email=user.email, success=True, created_at=utcnow()))
    session.flush()


def record_failure(session: Session, email: str) -> None:
    """Append a failed-login attempt for an email (FR-AUTH-7 throttling)."""
    session.add(LoginAttempt(email=email, success=False, created_at=utcnow()))
    session.flush()


def count_recent_failures(session: Session, email: str, *, within: timedelta) -> int:
    """Count failed logins for an email since ``now - within`` (FR-AUTH-7)."""
    since = datetime.now(UTC) - within
    return (
        session.scalar(
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.email == email,
                LoginAttempt.success.is_(False),
                LoginAttempt.created_at >= since,
            )
        )
        or 0
    )


def get_settings(session: Session, user_id: uuid.UUID) -> UserSettings | None:
    """Fetch the settings row for a user (creating it lazily if missing)."""
    settings = session.get(UserSettings, user_id)
    if settings is None:
        settings = UserSettings(user_id=user_id)
        session.add(settings)
        session.flush()
    return settings


def update_settings(
    session: Session,
    user_id: uuid.UUID,
    *,
    theme: str | None = None,
    default_language: str | None = None,
    default_difficulty: str | None = None,
) -> UserSettings:
    """Persist preference changes from the Settings page (PRD §8.8)."""
    settings = get_settings(session, user_id)
    assert settings is not None
    if theme is not None:
        settings.theme = theme
    if default_language is not None:
        settings.default_language = default_language
    if default_difficulty is not None:
        settings.default_difficulty = default_difficulty
    session.flush()
    return settings


def delete_user(session: Session, user_id: uuid.UUID) -> None:
    """Delete a user; all owned rows cascade (FR-DOC-8, §8.8 delete account)."""
    user = session.get(User, user_id)
    if user is not None:
        session.delete(user)
        session.flush()
