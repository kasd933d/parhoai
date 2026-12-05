"""Persistent-login sessions table (PRD §10.1 item 5, milestone M10).

Revision ID: 0002_sessions
Revises: 0001_initial
Create Date: 2026-12-05
"""
from __future__ import annotations

from alembic import op

# Revision identifiers, used by Alembic.
revision = "0002_sessions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # create_all() is checkfirst, so a database created after the model existed
    # (0001 runs the same metadata) is a no-op here; existing databases get the
    # new table. models.py stays the single source of truth (see 0001).
    from app.db.models import Base

    table = Base.metadata.tables["sessions"]
    Base.metadata.create_all(bind=op.get_bind(), tables=[table])


def downgrade() -> None:
    op.drop_table("sessions")
