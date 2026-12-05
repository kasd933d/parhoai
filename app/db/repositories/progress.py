"""Learning-progress repository (PRD §10.7, §14)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LearningProgress


def upsert(
    session: Session, user_id: uuid.UUID, topic_id: uuid.UUID, mastery: float, answered: int
) -> LearningProgress:
    """Store (or replace) the mastery for one user+topic."""
    row = session.get(LearningProgress, {"user_id": user_id, "topic_id": topic_id})
    if row is None:
        row = LearningProgress(
            user_id=user_id, topic_id=topic_id, mastery=mastery, answered=answered
        )
        session.add(row)
    else:
        row.mastery = mastery
        row.answered = answered
    session.flush()
    return row


def for_document(
    session: Session, user_id: uuid.UUID, topic_ids: list[uuid.UUID]
) -> dict[uuid.UUID, LearningProgress]:
    """Progress rows for a document's topics keyed by topic_id."""
    if not topic_ids:
        return {}
    rows = session.scalars(
        select(LearningProgress).where(
            LearningProgress.user_id == user_id, LearningProgress.topic_id.in_(topic_ids)
        )
    ).all()
    return {r.topic_id: r for r in rows}
