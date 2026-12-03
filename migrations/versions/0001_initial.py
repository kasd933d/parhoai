"""Initial schema — ParhoAI (PRD §14).

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-22
"""
from __future__ import annotations

from alembic import op

# Revision identifiers, used by Alembic.
revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The full schema is created from app.db.models metadata so there is a
    # single source of truth (models.py). Alembic tracks it as applied here;
    # future schema changes get their own revision files.
    from app.db.models import Base

    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    from app.db.models import Base

    Base.metadata.drop_all(bind=op.get_bind())
