"""Shared declarative base and column helpers (PRD §14).

Holds ``Base``, ``utcnow`` and ``new_uuid`` in their own module so that
:mod:`app.db.models` (account/usage tables) and :mod:`app.db.models_content`
(document/learning tables) can both use them without a circular import.
``app.db.models`` re-exports everything for callers.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import DeclarativeBase


def utcnow() -> datetime:
    """Timezone-aware UTC timestamp (all times in the DB are UTC)."""
    return datetime.now(UTC)


def new_uuid() -> uuid.UUID:
    """Generate a UUID4 primary key value."""
    return uuid.uuid4()


class Base(DeclarativeBase):
    """Declarative base for all ParhoAI tables."""
