"""Session-state helpers and the login gate (PRD §10.1, §11.5).

Every app page starts with :func:`require_login` which stops rendering when no
``user_id`` is in the session (FR-AUTH-6: identity comes from the session,
never from client-supplied ids).
"""

from __future__ import annotations

import uuid

import streamlit as st

from app.core.types import Style

# Session-state keys
KEY_USER_ID = "user_id"
KEY_USER_EMAIL = "user_email"
KEY_ACTIVE_DOC = "active_document_id"


def is_authenticated() -> bool:
    """True when a user is logged in this session."""
    return KEY_USER_ID in st.session_state and st.session_state[KEY_USER_ID] is not None


def get_user_id() -> uuid.UUID:
    """Return the authenticated user id (raises if called before login)."""
    if not is_authenticated():
        raise RuntimeError("require_login() must be called before get_user_id()")
    return uuid.UUID(str(st.session_state[KEY_USER_ID]))


def get_user_email() -> str:
    """Return the authenticated user's email."""
    return str(st.session_state.get(KEY_USER_EMAIL, ""))


def set_user(user_id: uuid.UUID, email: str) -> None:
    """Store the authenticated identity in session state (FR-AUTH-5 inverse)."""
    st.session_state[KEY_USER_ID] = str(user_id)
    st.session_state[KEY_USER_EMAIL] = email


def logout() -> None:
    """Clear the session state (FR-AUTH-5)."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()


def require_login() -> uuid.UUID:
    """Gate for every protected page; returns the user id or stops rendering.

    ``st.stop()`` aborts the run by raising, but its stubs are typed ``None`` —
    the explicit raise below is unreachable at runtime and only tells mypy the
    same thing.
    """
    if not is_authenticated():
        st.warning("Please log in to continue.")
        st.stop()
        raise RuntimeError("unreachable: st.stop() did not abort the run")
    return get_user_id()


# --------------------------------------------------------------------------- #
# Active document (one document per chat session — PRD §4.2 non-goal)
# --------------------------------------------------------------------------- #
def get_active_document_id() -> uuid.UUID | None:
    """Currently selected document id, if any."""
    raw = st.session_state.get(KEY_ACTIVE_DOC)
    return uuid.UUID(str(raw)) if raw else None


def set_active_document(document_id: uuid.UUID | None) -> None:
    """Select the active document (sidebar selector / Documents page)."""
    st.session_state[KEY_ACTIVE_DOC] = str(document_id) if document_id else None


def require_active_document() -> uuid.UUID:
    """Stop rendering with a friendly empty state when no document is selected."""
    doc_id = get_active_document_id()
    if doc_id is None:
        from app.ui.components import empty_state

        empty_state(
            title="No document selected",
            message="Upload a PDF or choose one from My Documents to get started.",
            action_label="Go to My Documents",
            action_page="2_Documents.py",
        )
        st.stop()
        raise RuntimeError("unreachable: st.stop() did not abort the run")
    return doc_id


# --------------------------------------------------------------------------- #
# Page style preferences
# --------------------------------------------------------------------------- #
def get_default_style() -> Style:
    """Build the default Style from the user's saved settings (PRD §8.8)."""
    from app.services import auth_service

    language = "simple_english"
    try:
        prefs = auth_service.get_preferences(get_user_id())
        if prefs is not None:
            language = prefs.default_language
    except Exception:  # noqa: BLE001 - preferences are non-critical
        pass
    return Style(language=language)  # type: ignore[arg-type]
