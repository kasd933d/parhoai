"""Authentication service (PRD §8.1, §10.1, §15).

Implements register / login / delete_account with bcrypt hashing, generic
error messages and failed-login throttling. All DB access goes through the
users repository; the service owns the transaction.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from app.core.errors import (
    EmailExistsError,
    InvalidCredentialsError,
    RateLimitedError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.security import (
    INVALID_CREDENTIALS_MESSAGE,
    hash_password,
    normalize_email,
    validate_email,
    validate_password,
    verify_password,
)
from app.db.engine import session_scope
from app.db.models import User, UserSettings
from app.db.repositories import users as users_repo

log = get_logger(__name__)

#: Throttling window and threshold (FR-AUTH-7).
FAILURE_WINDOW = timedelta(minutes=15)
MAX_FAILURES = 5


def register(email: str, password: str) -> User:
    """Create a new account and return the user (auto-login happens in the UI).

    Raises:
        ValidationError: invalid email/password policy.
        EmailExistsError: email already registered.
    """
    email_error = validate_email(email)
    if email_error:
        raise ValidationError(email_error)
    password_error = validate_password(password)
    if password_error:
        raise ValidationError(password_error)

    normalised = normalize_email(email)
    with session_scope() as session:
        if users_repo.email_exists(session, normalised):
            raise EmailExistsError()
        # Hashing happens inside the transaction; plaintext never stored/logged.
        user = users_repo.create_user(session, normalised, hash_password(password))
        log.info("user registered")  # no PII (NFR-10)
        return user


def login(email: str, password: str) -> User:
    """Verify credentials; returns the authenticated user.

    Raises:
        RateLimitedError: too many recent failures for this email (FR-AUTH-7).
        InvalidCredentialsError: always the same generic message (FR-AUTH-4).
    """
    normalised = normalize_email(email or "")

    with session_scope() as session:
        failures = users_repo.count_recent_failures(session, normalised, within=FAILURE_WINDOW)
        if failures >= MAX_FAILURES:
            # Throttled: even the correct password is refused (AC-AUTH-4).
            log.info("login blocked by throttle")
            raise RateLimitedError()

        user = users_repo.get_by_email(session, normalised)
        # Always run a verify to keep timing similar for unknown emails.
        ok = verify_password(password, user.password_hash) if user else False
        if not user or not ok:
            users_repo.record_failure(session, normalised)
            # Persist the failure before raising: session_scope rolls back on
            # exceptions, and the FR-AUTH-7 throttle counts on this row.
            session.commit()
            log.info("login failed")
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)

        users_repo.record_login_success(session, user)
        log.info("login succeeded")
        return user


def delete_account(user_id: UUID) -> None:
    """Delete a user and everything they own (cascade, PRD §8.8)."""
    with session_scope() as session:
        users_repo.delete_user(session, user_id)
        log.info("account deleted")


def get_preferences(user_id: UUID) -> UserSettings | None:
    """Saved UI preferences — theme / default language / difficulty (PRD §8.8)."""
    with session_scope() as session:
        return users_repo.get_settings(session, user_id)


def save_preferences(
    user_id: UUID,
    *,
    theme: str,
    default_language: str,
    default_difficulty: str,
) -> None:
    """Persist the Settings-page preferences (PRD §8.8)."""
    with session_scope() as session:
        users_repo.update_settings(
            session,
            user_id,
            theme=theme,
            default_language=default_language,
            default_difficulty=default_difficulty,
        )
        log.info("preferences saved")


def count_recent_failures(email: str) -> int:
    """Test/UX helper: failures in the throttle window for an email."""
    with session_scope() as session:
        return users_repo.count_recent_failures(
            session, normalize_email(email), within=FAILURE_WINDOW
        )
