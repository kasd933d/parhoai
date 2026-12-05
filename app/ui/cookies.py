"""Browser-cookie transport for persistent login (PRD §10.1 item 5, M10).

Thin, failure-tolerant wrapper around the vetted ``extra-streamlit-components``
CookieManager (library suitability verified — docs/VERIFICATION_LOG.md V8):

- The cookie carries an **opaque random token**; only its SHA-256 hash lives in
  the ``sessions`` table, so the value is worthless without the server row.
  JavaScript cookies cannot set ``HttpOnly``, hence the PRD's "HttpOnly-style"
  wording: nothing forgeable or sensitive is readable from the cookie.
- Every helper degrades to a no-op when the component is unavailable (bare
  mode, component error, AppTest without a browser) — the app then behaves
  exactly as before M10 and login stays session-only.

Two Streamlit realities shape this module (both verified in a real browser):

1. **One component instance per run.** The component key must be unique
   within a script run (Streamlit raises on duplicates) yet stable across
   runs (so the browser keeps its state). :func:`begin_run` is called first
   thing by the entry script — which Streamlit re-executes on every rerun —
   to drop the previous run's manager; construction then happens lazily, at
   most once per run, and each mutating call runs at most once per run too.
2. **Writes must not race a rerun.** A component iframe executes its JS only
   while mounted; ``st.rerun()`` right after ``set()`` unmounts it before the
   cookie is written (observed empirically — the cookie never appeared).
   Login/logout therefore *queue* the write/clear and the next run performs
   it (:func:`apply_pending`), where nothing removes the iframe immediately.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import streamlit as st

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

#: Cookie name (path=/ so every page can restore the session).
SESSION_COOKIE = "parhoai_session"
#: Component key — stable across runs, unique within one run.
_MANAGER_KEY = "parhoai_cookie_manager"
#: Session-state keys for work queued by the login/logout run.
_PENDING_WRITE_KEY = "pending_session_cookie"
_PENDING_CLEAR_KEY = "pending_cookie_clear"

_manager: Any | None = None
#: Mutating component calls already made this run (duplicate keys crash).
_ops: set[str] = set()


def begin_run() -> None:
    """Reset per-run cookie state (call once per run, first, from main.py)."""
    global _manager, _ops
    _manager = None
    _ops = set()


def _get_manager() -> Any | None:
    """The single CookieManager for this run, or ``None`` if unavailable."""
    global _manager
    if _manager is not None:
        return _manager
    try:
        from extra_streamlit_components import CookieManager

        _manager = CookieManager(key=_MANAGER_KEY)
    except Exception as exc:  # noqa: BLE001 - component must never break the app
        log.warning("cookie component unavailable (%s); login is session-only", type(exc).__name__)
        return None
    return _manager


def read_session_token() -> str | None:
    """The raw session token from the browser cookie, if present."""
    try:
        manager = _get_manager()
        if manager is None:
            return None
        value = manager.get(SESSION_COOKIE)
    except Exception as exc:  # noqa: BLE001
        log.warning("cookie read failed (%s)", type(exc).__name__)
        return None
    return str(value) if value else None


def write_session_token(token: str) -> bool:
    """Persist ``token`` in the browser for the configured session lifetime.

    Runs at most once per script run (the component key is per-run unique).
    Returns True when the cookie was handed to the component.
    """
    if "write" in _ops:
        return False
    _ops.add("write")
    try:
        manager = _get_manager()
        if manager is None:
            return False
        ttl_days = get_settings().session_ttl_days
        now = datetime.now(UTC)
        manager.set(
            SESSION_COOKIE,
            token,
            key="set_session_cookie",
            path="/",
            max_age=ttl_days * 24 * 60 * 60,
            expires_at=now + timedelta(days=ttl_days),
            same_site="lax",
        )
    except Exception as exc:  # noqa: BLE001 - stretch feature, never block login
        log.warning("cookie write failed (%s)", type(exc).__name__)
        return False
    return True


def clear_session_token() -> None:
    """Delete the browser cookie (logout / expired session). Best-effort.

    Runs at most once per script run.
    """
    if "clear" in _ops:
        return
    _ops.add("clear")
    try:
        manager = _get_manager()
        if manager is None:
            return
        # CookieManager.delete() ends with `del self.cookies[name]`, which
        # raises KeyError when the component has not reported cookies yet
        # (fresh run). Seed the key so the browser-side delete always runs.
        manager.cookies.setdefault(SESSION_COOKIE, "")
        manager.delete(SESSION_COOKIE, key="delete_session_cookie")
    except Exception as exc:  # noqa: BLE001
        log.warning("cookie delete failed (%s)", type(exc).__name__)


def cleared_this_run() -> bool:
    """True when this run already queued a browser-cookie deletion."""
    return "clear" in _ops


def defer_session_token(token: str) -> None:
    """Queue the login cookie for the next run (see module docstring, point 2)."""
    st.session_state[_PENDING_WRITE_KEY] = token


def defer_clear() -> None:
    """Queue a browser-cookie deletion for the next run (logout)."""
    st.session_state[_PENDING_CLEAR_KEY] = True


def apply_pending() -> None:
    """Perform work queued by the previous run — called first from main.py.

    The entry script re-executes on every rerun, so this always runs in a
    fresh per-run context where the set/delete iframes get to execute before
    any subsequent rerun can unmount them.
    """
    token = st.session_state.pop(_PENDING_WRITE_KEY, None)
    if token:
        write_session_token(str(token))
    if st.session_state.pop(_PENDING_CLEAR_KEY, False):
        clear_session_token()
