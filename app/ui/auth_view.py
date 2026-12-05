"""Landing page + Login/Register card (PRD §11.3 A).

Shown to unauthenticated visitors. Validation messages render inline under
fields in red text (not colour alone — NFR-5).
"""

from __future__ import annotations

import uuid

import streamlit as st

from app.core.errors import (
    EmailExistsError,
    InvalidCredentialsError,
    ParhoError,
    RateLimitedError,
    ValidationError,
)
from app.core.logging import get_logger
from app.services import auth_service
from app.ui import components, state

log = get_logger(__name__)


def _field_error(message: str) -> None:
    """Inline field error with an icon so it is not colour-only (NFR-5)."""
    st.markdown(
        f'<p style="color:#DC2626;font-size:.85rem;margin:.2rem 0 0;">⚠ {message}</p>',
        unsafe_allow_html=True,
    )


def _start_persistent_session(user_id: uuid.UUID) -> None:
    """Issue the 7-day login cookie (PRD §10.1 item 5, milestone M10).

    The cookie itself is written on the next run: this run ends in
    ``st.rerun()``, which would unmount the component iframe before its JS
    could set the cookie (app/ui/cookies.py module docstring). Best-effort —
    if the ``sessions`` table is unavailable, login still succeeds.
    """
    try:
        from app.services import session_service
        from app.ui import cookies

        cookies.defer_session_token(session_service.create_session(user_id))
    except Exception:  # noqa: BLE001 - stretch feature must never block login
        log.warning("persistent login unavailable; falling back to session-only", exc_info=True)


def _render_login() -> None:
    """Login form; errors are generic per FR-AUTH-4."""
    with st.form("login_form", clear_on_submit=False):
        email = st.text_input("Email", key="login_email", autocomplete="email")
        password = st.text_input(
            "Password", type="password", key="login_password", autocomplete="current-password"
        )
        submitted = st.form_submit_button("Log in", type="primary", use_container_width=True)
        if not submitted:
            return
        try:
            user = auth_service.login(email, password)
        except RateLimitedError as exc:
            st.warning(exc.user_message)
            return
        except InvalidCredentialsError as exc:
            _field_error(exc.user_message)
            return
        except ParhoError as exc:
            _field_error(exc.user_message)
            return
        state.set_user(user.id, user.email)
        _start_persistent_session(user.id)
        st.rerun()


def _render_register() -> None:
    """Register form with inline policy validation (FR-AUTH-1)."""
    with st.form("register_form", clear_on_submit=False):
        email = st.text_input("Email", key="reg_email", autocomplete="email")
        password = st.text_input(
            "Password",
            type="password",
            key="reg_password",
            help="At least 8 characters, with at least one letter and one digit.",
            autocomplete="new-password",
        )
        confirm = st.text_input("Confirm password", type="password", key="reg_confirm")
        submitted = st.form_submit_button(
            "Create account", type="primary", use_container_width=True
        )
        if not submitted:
            return
        if password != confirm:
            _field_error("Passwords do not match.")
            return
        try:
            user = auth_service.register(email, password)
        except (ValidationError, EmailExistsError) as exc:
            _field_error(exc.user_message)
            return
        except ParhoError as exc:
            _field_error(exc.user_message)
            return
        state.set_user(user.id, user.email)
        _start_persistent_session(user.id)
        st.success("Account created — welcome to ParhoAI!")
        st.rerun()


def render_landing() -> None:
    """Full landing screen: hero left, auth card right (PRD §11.3 A)."""
    left, right = st.columns([1.1, 0.9], gap="large")

    with left:
        st.markdown(
            """
            <div class="ph-hero">
              <h1>Upload your notes.<br>Understand them. Test yourself. Pass.</h1>
              <p>ParhoAI turns your own PDFs into a personal tutor — grounded answers
              with page numbers, summaries, quizzes and Roman Urdu explanations.</p>
              <ul>
                <li>🔎 Answers cited from <strong>your</strong> document, page by page</li>
                <li>🙋 Honest “not in your document” when the notes don’t contain it</li>
                <li>🇵🇰 Works with <strong>Roman Urdu</strong>, Simple English and English</li>
              </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.caption("Your document text is processed by an AI provider to answer your questions.")

    with right:
        components.brand_header("Your Personal AI Study Assistant")
        notice = state.pop_auth_notice()
        if notice:
            st.info(notice)  # PRD §16 "session expired" row: redirect with info notice
        tab_login, tab_register = st.tabs(["Log in", "Register"])
        with tab_login:
            _render_login()
        with tab_register:
            _render_register()
        st.caption(
            "🔒 Passwords are stored only as bcrypt hashes. Your data is private to your account."
        )
