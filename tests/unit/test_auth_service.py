"""Auth service tests (PRD §18.3, acceptance AC-AUTH-1..4)."""

from __future__ import annotations

import pytest

from app.core.errors import (
    EmailExistsError,
    InvalidCredentialsError,
    RateLimitedError,
    ValidationError,
)
from app.core.security import verify_password
from app.db.engine import session_scope
from app.db.repositories import users as users_repo
from app.services import auth_service


def _register(email: str = "student@example.com", password: str = "Study2026"):
    return auth_service.register(email, password)


# --------------------------------------------------------------------------- #
# AC-AUTH-1: registration stores bcrypt hash, different from password
# --------------------------------------------------------------------------- #
def test_register_stores_bcrypt_hash() -> None:
    user = _register()
    assert user.password_hash != "Study2026"
    assert verify_password("Study2026", user.password_hash)
    assert user.password_hash.startswith("$2")


def test_register_normalises_email() -> None:
    user = _register("  Mixed@Case.Com ")
    assert user.email == "mixed@case.com"


# --------------------------------------------------------------------------- #
# AC-AUTH-2: duplicate email refused with safe message
# --------------------------------------------------------------------------- #
def test_duplicate_email_refused() -> None:
    _register()
    with pytest.raises(EmailExistsError) as exc:
        _register()
    assert "already exists" in exc.value.user_message.lower()


def test_duplicate_email_case_insensitive() -> None:
    _register("user@x.com")
    with pytest.raises(EmailExistsError):
        _register("USER@X.COM")


# --------------------------------------------------------------------------- #
# AC-AUTH-3: wrong password error identical to unknown-email error
# --------------------------------------------------------------------------- #
def test_wrong_password_and_unknown_email_same_message() -> None:
    _register()
    with pytest.raises(InvalidCredentialsError) as wrong_pw:
        auth_service.login("student@example.com", "WrongPass1")
    with pytest.raises(InvalidCredentialsError) as unknown:
        auth_service.login("nobody@example.com", "WrongPass1")
    assert wrong_pw.value.user_message == unknown.value.user_message
    assert wrong_pw.value.user_message == "Invalid email or password"


def test_login_success_returns_user() -> None:
    _register()
    user = auth_service.login("student@example.com", "Study2026")
    assert user.email == "student@example.com"
    assert user.last_login_at is not None


# --------------------------------------------------------------------------- #
# AC-AUTH-4: 5 failures block the 6th attempt even with the correct password
# --------------------------------------------------------------------------- #
def test_throttle_blocks_after_five_failures() -> None:
    _register()
    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            auth_service.login("student@example.com", "WrongPass1")
    # 6th attempt: even the correct password is refused (FR-AUTH-7)
    with pytest.raises(RateLimitedError):
        auth_service.login("student@example.com", "Study2026")
    # And the safe message does not reveal anything else
    with pytest.raises(RateLimitedError) as exc:
        auth_service.login("student@example.com", "Study2026")
    assert "15 minutes" in exc.value.user_message


# --------------------------------------------------------------------------- #
# Validation errors
# --------------------------------------------------------------------------- #
def test_register_rejects_weak_password() -> None:
    with pytest.raises(ValidationError) as exc:
        auth_service.register("ok@x.com", "short")
    assert "at least 8" in exc.value.user_message


def test_register_rejects_bad_email() -> None:
    with pytest.raises(ValidationError):
        auth_service.register("not-an-email", "Study2026")


def test_register_rejects_password_without_digit() -> None:
    with pytest.raises(ValidationError) as exc:
        auth_service.register("ok@x.com", "OnlyLetters")
    assert "digit" in exc.value.user_message


# --------------------------------------------------------------------------- #
# Delete account (PRD §8.8)
# --------------------------------------------------------------------------- #
def test_delete_account_removes_user() -> None:
    user = _register()
    auth_service.delete_account(user.id)
    with session_scope() as s:
        assert users_repo.get_by_id(s, user.id) is None


def test_delete_account_removes_owned_data() -> None:
    """PRD §8.8/§17: deleting an account removes documents and chats too.

    The FKs rely on ``PRAGMA foreign_keys=ON`` (set in ``db/engine.py``);
    without it SQLite would silently leave orphaned user data behind.
    """
    import uuid

    from sqlalchemy import func, select

    from app.db.models import ChatSession, Document, Message
    from app.db.repositories import documents as docs_repo

    user = _register("cascade@example.com")
    with session_scope() as s:
        doc = docs_repo.create(
            s,
            Document(
                user_id=user.id,
                filename="notes.pdf",
                file_hash=uuid.uuid4().hex * 2,
                size_bytes=1024,
                page_count=3,
                char_count=600,
                status="ready",
            ),
        )
        chat = ChatSession(user_id=user.id, document_id=doc.id, title="t")
        s.add(chat)
        s.flush()
        s.add(Message(session_id=chat.id, role="user", content="hi"))

    auth_service.delete_account(user.id)

    with session_scope() as s:
        def count(model) -> int:  # noqa: ANN001
            return s.execute(
                select(func.count()).select_from(model).where(model.user_id == user.id)
            ).scalar()

        assert count(Document) == 0, "documents must cascade with the account"
        assert count(ChatSession) == 0, "chat sessions must cascade with the account"
        assert users_repo.get_by_id(s, user.id) is None
        # Messages hang off chat_sessions (one level deeper) — also gone.
        orphans = s.execute(
            select(func.count()).select_from(Message)
        ).scalar()
        assert orphans == 0
