"""SQLAlchemy engine/session factory (PRD §14, §20).

SQLite for local dev, PostgreSQL via ``DATABASE_URL`` in production.
Sessions are created per-request by services through :func:`session_scope`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.errors import DatabaseError
from app.core.logging import get_logger

log = get_logger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _make_engine(url: str) -> Engine:
    """Create an engine with SQLite foreign-key enforcement enabled."""
    if url.startswith("sqlite"):
        kwargs: dict = {
            "connect_args": {"check_same_thread": False},
            "future": True,
        }
        if ":memory:" in url:
            # In-memory SQLite is per-connection: without StaticPool each new
            # thread would get its own empty database (AppTest runs the script
            # on a separate thread). Share one connection across the process.
            from sqlalchemy.pool import StaticPool

            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _record):  # type: ignore[no-untyped-def]
            # ON DELETE CASCADE requires foreign keys to be ON in SQLite.
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine
    # PostgreSQL: TLS handled by the connection string (SEC-11).
    return create_engine(url, pool_pre_ping=True, future=True)


def get_engine() -> Engine:
    """Return the process-wide engine (created lazily)."""
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        _engine = _make_engine(settings.database_url)
        _session_factory = sessionmaker(
            bind=_engine, autoflush=False, expire_on_commit=False, future=True
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the process-wide session factory."""
    get_engine()
    assert _session_factory is not None
    return _session_factory


@contextmanager
def session_scope() -> Iterator[Session]:
    """Provide a transactional session; commits on success, rolls back on error.

    Services use this so a failed write never leaves partial data (PRD §17).
    Storage failures are converted to :class:`DatabaseError` (§17 "DB failure"
    row): the trace is logged server-side (SEC-10) and the caller sees only
    the safe user message.
    """
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        log.error("database failure: %s", type(exc).__name__, exc_info=True)
        raise DatabaseError() from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def reset_engine() -> None:
    """Dispose the engine (tests swap ``DATABASE_URL`` between cases)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
