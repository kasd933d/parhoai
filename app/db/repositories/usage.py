"""Usage-log repository: AI telemetry + per-user rate limiting (NFR-9/10)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import UsageLog


def record(
    session: Session,
    *,
    user_id: uuid.UUID | None,
    feature: str,
    provider: str,
    model: str | None,
    status: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    latency_ms: int | None = None,
) -> UsageLog:
    """Append one AI-call record (no payloads, no PII — NFR-10)."""
    row = UsageLog(
        user_id=user_id,
        feature=feature,
        provider=provider,
        model=model,
        status=status,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
    )
    session.add(row)
    session.flush()
    return row


def count_since(session: Session, user_id: uuid.UUID, since: datetime) -> int:
    """AI calls by a user since ``since`` (rate-limit window, §13.10)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(UsageLog)
            .where(UsageLog.user_id == user_id, UsageLog.created_at >= since)
        )
        or 0
    )


def count_in_windows(session: Session, user_id: uuid.UUID) -> tuple[int, int]:
    """Return (last_10min_count, today_count) for quota display/enforcement."""
    now = datetime.now(UTC)
    ten_min_ago = now - timedelta(minutes=10)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    window_10 = count_since(session, user_id, ten_min_ago)
    window_day = count_since(session, user_id, today_start)
    return window_10, window_day


def usage_stats(session: Session, user_id: uuid.UUID) -> dict[str, int]:
    """Summary counts for the Settings page (PRD §8.8 usage counts)."""
    window_10, window_day = count_in_windows(session, user_id)
    total = (
        session.scalar(
            select(func.count()).select_from(UsageLog).where(UsageLog.user_id == user_id)
        )
        or 0
    )
    return {"last_10_min": window_10, "today": window_day, "total": total}
