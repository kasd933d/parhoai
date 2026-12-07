"""SQLAlchemy models for the ParhoAI schema (PRD §14).

Notes:
- UUID primary keys via SQLAlchemy ``Uuid`` (CHAR(36) on SQLite, UUID on PG).
- All timestamps UTC.
- Embeddings stored as float32 little-endian bytes (PRD §14 helpers).
- Owned tables carry ``user_id``; child rows are reached only after the
  parent's ownership is verified by a repository/service (PRD §14 rules).

NFR-7 split: :mod:`app.db.models_base` holds the shared ``Base``/helpers and
:mod:`app.db.models_content` the document and learning tables. This module
defines the account/usage tables and re-exports every model, so existing
``from app.db.models import ...`` imports keep working.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models_base import Base, new_uuid, utcnow
from app.db.models_content import (
    AttemptAnswer,
    ChatSession,
    Chunk,
    Document,
    LearningProgress,
    Message,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    Summary,
    Topic,
)

__all__ = [
    "Base",
    "AttemptAnswer",
    "ChatSession",
    "Chunk",
    "Document",
    "LearningProgress",
    "LoginAttempt",
    "Message",
    "Quiz",
    "QuizAttempt",
    "QuizQuestion",
    "Summary",
    "Topic",
    "UsageLog",
    "User",
    "UserSession",
    "UserSettings",
    "new_uuid",
    "utcnow",
]


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    settings: Mapped[UserSettings | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class LoginAttempt(Base):
    """Failed/successful login records used for throttling (FR-AUTH-7)."""

    __tablename__ = "login_attempts"
    __table_args__ = (Index("ix_login_attempts_email_time", "email", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class UserSession(Base):
    """Server-side persistent-login session (PRD §10.1 item 5, milestone M10).

    The browser holds an opaque random token in its cookie; only the SHA-256
    hash of that token is stored here, so a leaked database row can never be
    replayed as a login. ``expires_at`` enforces the 7-day lifetime.
    """

    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_user_time", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    theme: Mapped[str] = mapped_column(
        String(10), default="system", nullable=False
    )  # light|dark|system
    default_language: Mapped[str] = mapped_column(
        String(20), default="simple_english", nullable=False
    )
    default_difficulty: Mapped[str] = mapped_column(String(10), default="mixed", nullable=False)

    user: Mapped[User] = relationship(back_populates="settings")


class UsageLog(Base):
    """AI call telemetry for rate limiting + observability (NFR-9/10)."""

    __tablename__ = "usage_log"
    __table_args__ = (Index("ix_usage_user_time", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    feature: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # chat|summary|quiz|topics|embed|explain
    provider: Mapped[str] = mapped_column(String(30), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # ok|error|rate_limited|timeout
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
