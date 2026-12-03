"""Create the ParhoAI database tables (PRD §20.2 local run).

Usage:  python scripts/init_db.py
Equivalent to `alembic upgrade head` for the initial schema.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running as a script from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.logging import get_logger  # noqa: E402
from app.db.engine import get_engine  # noqa: E402
from app.db.models import Base  # noqa: E402

log = get_logger(__name__)


def main() -> int:
    """Create all tables and report success."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    log.info("Database tables are up to date.")
    print("OK: database tables created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
