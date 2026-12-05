"""Per-user AI rate limiting (PRD §13.10, NFR-9).

Limits (configurable): 20 AI requests / 10 minutes and 100 / day per user,
counted from the ``usage_log`` table. Settings shows the remaining quota.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from app.core.config import get_settings
from app.core.errors import ParhoError
from app.core.logging import get_logger
from app.db.engine import session_scope
from app.db.repositories import usage as usage_repo

log = get_logger(__name__)

#: Features that consume AI quota (usage_log.feature values).
AI_FEATURES = ("chat", "summary", "quiz", "topics", "embed", "explain", "revision")


class AIRateLimitError(ParhoError):
    """App-level AI quota hit (distinct message from login throttling)."""

    user_message = (
        "You've hit your ParhoAI usage limit for now. Please try again in a few "
        "minutes — Settings shows your remaining quota."
    )
    code = "ai_app_rate_limited"


def _counts(user_id: uuid.UUID) -> tuple[int, int]:
    """Return (ai_calls_last_10_min, ai_calls_today) for a user."""
    now = datetime.now(UTC)
    ten_min_ago = now - timedelta(minutes=10)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as session:
        used_10 = usage_repo.count_since(session, user_id, ten_min_ago)
        used_day = usage_repo.count_since(session, user_id, today_start)
    return used_10, used_day


def check_ai_quota(user_id: uuid.UUID) -> tuple[int, int]:
    """Enforce the per-user AI quota before making an AI call.

    Raises:
        AIRateLimitError: when either window is exhausted.
    """
    settings = get_settings()
    used_10, used_day = _counts(user_id)
    if used_10 >= settings.ai_requests_per_10_min or used_day >= settings.ai_requests_per_day:
        log.info("ai quota hit for user (10min=%d day=%d)", used_10, used_day)
        raise AIRateLimitError()
    return used_10, used_day


def remaining_quota(user_id: uuid.UUID) -> dict[str, int]:
    """Quota remaining in each window (Settings page, PRD §13.10)."""
    settings = get_settings()
    used_10, used_day = _counts(user_id)
    return {
        "per_10_min": max(0, settings.ai_requests_per_10_min - used_10),
        "per_day": max(0, settings.ai_requests_per_day - used_day),
        "used_10_min": used_10,
        "used_today": used_day,
    }


class timed_usage:
    """Context manager that records one AI call into ``usage_log``.

    Usage::

        with timed_usage(user_id, "chat", llm.name) as t:
            result = llm.generate(...)
        # t.result / t.tokens_in / t.tokens_out are available afterwards
    """

    def __init__(
        self,
        user_id: uuid.UUID | None,
        feature: str,
        provider: str,
        model: str | None = None,
    ) -> None:
        self.user_id = user_id
        self.feature = feature
        self.provider = provider
        self.model = model
        self.status = "ok"
        self.tokens_in: int | None = None
        self.tokens_out: int | None = None
        self._started = 0.0

    def __enter__(self) -> timed_usage:
        self._started = time.monotonic()
        return self

    def __exit__(self, exc_type, exc, tb) -> Literal[False]:  # noqa: ANN001
        latency_ms = int((time.monotonic() - self._started) * 1000)
        if exc is not None:
            name = type(exc).__name__
            if "Rate" in name or "Quota" in name:
                self.status = "rate_limited"
            elif "Timeout" in name or "AIUnavailable" in name:
                self.status = "timeout" if "Timeout" in name else "error"
            else:
                self.status = "error"
        try:
            with session_scope() as session:
                usage_repo.record(
                    session,
                    user_id=self.user_id,
                    feature=self.feature,
                    provider=self.provider,
                    model=self.model,
                    status=self.status,
                    input_tokens=self.tokens_in,
                    output_tokens=self.tokens_out,
                    latency_ms=latency_ms,
                )
        except Exception:  # noqa: BLE001 - telemetry must never break the app
            log.warning("failed to record usage telemetry")
        return False  # never swallow the original exception

    def record_tokens(self, input_tokens: int | None, output_tokens: int | None) -> None:
        """Attach token counts from an LLMResult before exiting the block."""
        self.tokens_in = input_tokens
        self.tokens_out = output_tokens
