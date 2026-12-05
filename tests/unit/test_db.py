"""DB engine + models tests (M0 Definition of Done)."""

from __future__ import annotations

import uuid

from sqlalchemy import inspect

from app.db.engine import session_scope
from app.db.models import Document, User
from app.db.repositories import documents as docs_repo
from app.db.repositories import users as users_repo


def test_all_tables_created() -> None:
    """Schema from models.py is created on the test engine."""
    from app.db.engine import get_engine

    names = set(inspect(get_engine()).get_table_names())
    expected = {
        "users",
        "login_attempts",
        "user_settings",
        "documents",
        "chunks",
        "chat_sessions",
        "messages",
        "summaries",
        "topics",
        "quizzes",
        "quiz_questions",
        "quiz_attempts",
        "attempt_answers",
        "learning_progress",
        "usage_log",
    }
    assert expected.issubset(names)


def test_user_and_settings_created_together() -> None:
    """Creating a user also creates their default settings row (PRD §14)."""
    with session_scope() as s:
        user = users_repo.create_user(s, "a@b.com", "hash")
        s.flush()
        settings = users_repo.get_settings(s, user.id)
        assert settings is not None
        assert settings.theme == "system"
        assert settings.default_language == "simple_english"
        assert settings.default_difficulty == "mixed"


def test_document_cascade_delete() -> None:
    """Deleting a user removes documents (FK cascade, FR-DOC-8/§8.8)."""
    with session_scope() as s:
        user = users_repo.create_user(s, "c@d.com", "hash")
        s.flush()
        doc = Document(
            user_id=user.id, filename="x.pdf", file_hash="0" * 64, size_bytes=10, status="ready"
        )
        docs_repo.create(s, doc)
        assert docs_repo.count_documents(s, user.id) == 1

    with session_scope() as s:
        users_repo.delete_user(s, user.id)

    with session_scope() as s:
        assert docs_repo.count_documents(s, user.id) == 0
        assert users_repo.get_by_id(s, user.id) is None


def test_document_scoped_by_user() -> None:
    """A document is only visible to its owner (SEC-6)."""
    with session_scope() as s:
        owner = users_repo.create_user(s, "owner@x.com", "h")
        other = users_repo.create_user(s, "other@x.com", "h")
        s.flush()
        doc = Document(
            user_id=owner.id, filename="x.pdf", file_hash="1" * 64, size_bytes=10, status="ready"
        )
        docs_repo.create(s, doc)
        assert docs_repo.get_by_id(s, owner.id, doc.id) is not None
        assert docs_repo.get_by_id(s, other.id, doc.id) is None


def test_duplicate_hash_detection() -> None:
    """FR-DOC-7: same user + same SHA-256 is found for dedup."""
    with session_scope() as s:
        user = users_repo.create_user(s, "dup@x.com", "h")
        s.flush()
        doc = Document(
            user_id=user.id, filename="a.pdf", file_hash="2" * 64, size_bytes=5, status="ready"
        )
        docs_repo.create(s, doc)
        assert docs_repo.find_by_hash(s, user.id, "2" * 64) is not None
        assert docs_repo.find_by_hash(s, user.id, "3" * 64) is None


def test_uuid_roundtrip() -> None:
    """UUIDs persist correctly across sessions (SQLite CHAR(36))."""
    uid = uuid.uuid4()
    with session_scope() as s:
        user = User(email="u@v.com", password_hash="h")
        user.id = uid
        s.add(user)
    with session_scope() as s:
        fetched = users_repo.get_by_id(s, uid)
        assert fetched is not None
        assert fetched.id == uid


def test_settings_update() -> None:
    """Settings persist changes (PRD §8.8)."""
    with session_scope() as s:
        user = users_repo.create_user(s, "p@q.com", "h")
        s.flush()
        users_repo.update_settings(
            s, user.id, theme="dark", default_language="roman_urdu", default_difficulty="hard"
        )
    with session_scope() as s:
        settings = users_repo.get_settings(s, user.id)
        assert settings.theme == "dark"
        assert settings.default_language == "roman_urdu"
        assert settings.default_difficulty == "hard"
