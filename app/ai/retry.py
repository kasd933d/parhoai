"""Retry with exponential backoff + jitter for transient AI failures (PRD §13.10).

Retry on: timeout, connection errors, HTTP 429, 500/503.
Backoff: 1 s → 2 s → 4 s (max 3 attempts), honouring ``Retry-After`` when the
provider supplies it — as a header *or* in the error body (Google's embed 429
says "Please retry in 47.87s" in the body only; bug #31). Never logs payloads
or keys.
"""

from __future__ import annotations

import random
import re
import time
from collections.abc import Callable
from typing import TypeVar

from app.core.errors import (
    AIQuotaExceededError,
    AIRateLimitedError,
    AIUnavailableError,
    EmptyAIResponseError,
    ParhoError,
)
from app.core.logging import get_logger

log = get_logger(__name__)

T = TypeVar("T")

#: Max attempts including the first (PRD: max 3).
MAX_ATTEMPTS = 3
BASE_DELAY_SECONDS = 1.0
MAX_DELAY_SECONDS = 8.0
#: Cap when honouring a provider-supplied delay (header or body). Google's
#: free-tier embed 429 asks to wait ~48 s — the 8 s backoff cap would retry
#: inside the same exhausted window and fail again (bug #31).
MAX_RETRY_AFTER_SECONDS = 60.0
#: Google's body convention: "Please retry in 47.878499795s."
_RETRY_IN_BODY = re.compile(r"retry in ([\d.]+)\s*s", re.IGNORECASE)
#: Calls that should never be retried (permanent client errors).
_FATAL_STATUS_CODES = {400, 401, 403, 404}


class TransientAIError(Exception):
    """Wrapper marking an error as retryable, optionally with Retry-After."""

    def __init__(self, message: str = "", *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class PermanentAIError(Exception):
    """Non-retryable provider error (bad request, auth, quota)."""


def _classify(exc: Exception) -> Exception:
    """Map provider exceptions to ParhoAI user-facing errors."""
    # google-genai / httpx style attributes, kept duck-typed to avoid imports.
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(status, int):
        if status == 429:
            retry_after = None
            headers = getattr(exc, "headers", None)
            if headers:
                raw = headers.get("retry-after") or headers.get("Retry-After")
                try:
                    retry_after = float(raw) if raw else None
                except (TypeError, ValueError):
                    retry_after = None
            # Body mentioning quota = daily limit, otherwise "busy".
            body = str(getattr(exc, "message", "")) or str(exc)
            if retry_after is None:
                # Google embeds the delay in the body, not a header:
                # "Please retry in 47.878499795s." (bug #31).
                match = _RETRY_IN_BODY.search(body)
                if match:
                    retry_after = float(match.group(1))
            # A provider-supplied short delay means a per-minute rate window,
            # even when the body also says "quota" (Google's wording).
            if retry_after is None and "quota" in body.lower() and "rate" not in body.lower():
                return AIQuotaExceededError()
            err = AIRateLimitedError()
            err.retry_after = retry_after  # type: ignore[attr-defined]
            return err
        if status in _FATAL_STATUS_CODES:
            return PermanentAIError(str(exc))
        if status >= 500:
            return TransientAIError(str(exc))
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return TransientAIError(str(exc))
    # httpx-style timeouts
    if exc.__class__.__name__ in (
        "TimeoutException",
        "ConnectError",
        "ReadTimeout",
        "WriteTimeout",
    ):
        return TransientAIError(str(exc))
    return exc  # unknown → treated as permanent


def to_parho_error(exc: Exception) -> ParhoError:
    """Map a provider exception to a safe ParhoAI error **without** retrying.

    Used by streaming paths (FR-CHAT-9): once text has been yielded the call
    cannot be replayed, so transient failures surface immediately with the
    same §17 messages as the non-streaming path.
    """
    if isinstance(exc, ParhoError):
        return exc
    classified = _classify(exc)
    if isinstance(classified, ParhoError):
        return classified
    # Permanent or transient-mid-stream: both surface as "couldn't reach".
    return AIUnavailableError()


def call_with_retry(
    fn: Callable[[], T],
    *,
    what: str = "ai call",
    max_attempts: int = MAX_ATTEMPTS,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Run ``fn`` with backoff; raise a safe ParhoAI error when exhausted.

    Raises:
        AIRateLimitedError / AIQuotaExceededError / AIUnavailableError: after
            retries are exhausted or on a permanent provider failure.
        EmptyAIResponseError / ProviderNotConfiguredError: re-raised unchanged
            so their §17 user messages are never hidden behind a generic one.
    """
    last_error: Exception | None = None
    empty_retries = 0
    for attempt in range(max_attempts):
        try:
            return fn()
        except ParhoError as exc:
            # Errors that already carry a safe §17 user message keep it —
            # never re-wrap (a wrapped ProviderNotConfiguredError would tell
            # the owner "couldn't reach the AI service" instead of naming the
            # missing configuration).
            if isinstance(exc, EmptyAIResponseError) and empty_retries < 1:
                # §17 recovery for empty responses: auto-retry once.
                empty_retries += 1
                log.warning("%s empty response, retrying once", what)
                continue
            raise
        except Exception as exc:  # noqa: BLE001 - classified below
            classified = _classify(exc)
            if isinstance(classified, (AIRateLimitedError, AIQuotaExceededError)):
                # Rate limits: respect the provider's delay once per attempt,
                # then surface to the user (§13.10 / §17).
                retry_after = getattr(classified, "retry_after", None)
                if attempt < max_attempts - 1 and retry_after:
                    sleep(min(float(retry_after), MAX_RETRY_AFTER_SECONDS))
                    last_error = classified
                    continue
                log.warning("%s rate limited (attempt %d)", what, attempt + 1)
                raise classified from exc
            if isinstance(classified, PermanentAIError):
                log.warning("%s permanent failure: %s", what, type(exc).__name__)
                raise AIUnavailableError() from exc
            if not isinstance(classified, TransientAIError):
                # Unknown exception type: do not retry (avoid hiding bugs).
                log.warning("%s failed with %s", what, type(exc).__name__)
                raise AIUnavailableError() from exc
            last_error = classified
            if attempt < max_attempts - 1:
                delay = min(BASE_DELAY_SECONDS * (2**attempt), MAX_DELAY_SECONDS)
                delay += random.uniform(0, 0.25)  # jitter
                log.warning("%s transient failure, retrying in %.1fs", what, delay)
                sleep(delay)
    log.warning("%s exhausted retries", what)
    raise AIUnavailableError() from last_error
