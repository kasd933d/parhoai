"""Structured logging for ParhoAI (PRD NFR-10).

Rules: no PII (emails, user ids), no document text, no API keys, no payloads.
Every log line carries a short correlation id so a user-visible error reference
(e.g. "ref 8F3A2C") can be matched to server-side detail (PRD §17).
"""

from __future__ import annotations

import logging
import secrets
import sys

_CONFIGURED = False

#: Log format: time, level, logger, correlation id, message.
_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | [%(correlation_id)s] %(message)s"


class _CorrelationFilter(logging.Filter):
    """Injects a per-record correlation id (generated if absent)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id") or not record.correlation_id:
            record.correlation_id = new_correlation_id()
        return True


def new_correlation_id() -> str:
    """Short opaque reference safe to show to users (PRD §17 unknown error)."""
    return secrets.token_hex(3).upper()


def setup_logging(level: int = logging.INFO) -> None:
    """Configure the root logger once; safe to call repeatedly."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(_FORMAT, datefmt="%Y-%m-%d %H:%M:%S"))
    handler.addFilter(_CorrelationFilter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a logger with the correlation filter attached."""
    setup_logging()
    logger = logging.getLogger(name)
    return logger
