"""Landing page + Login/Register card (PRD §11.3 A).

Shown to unauthenticated visitors. The landing is built as semantic HTML via
``st.markdown`` — one ``<h1>`` (the tagline), logical ``<h2>`` section
headings, a numbers section whose values are verified against the code, a
keyword marquee that is decorative only (the same words also exist as plain
text) and a closing CTA that opens the register tab.

Validation messages render inline under fields with an icon, never colour
alone (NFR-5).
"""

from __future__ import annotations

import html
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

# Real facts — each value verified against the code before publication:
#   3 languages   -> app/core/types.py LANGUAGE_LABELS (english, simple_english, roman_urdu)
#   5 modes       -> app/pages/4_Summaries.py MODE_LABELS (short, detailed, key_points,
#                    revision_notes, topics)
#   3 quiz levels -> app/core/types.py Difficulty (easy, medium, hard; "mixed" is a
#                    cross-level selection, not a level)
#   150 pages     -> app/core/config.py max_pages default = 150
_NUMBERS: tuple[tuple[str, str, str], ...] = (
    ("3", "Languages", "English, Simple English and Roman Urdu."),
    ("5", "Summary modes", "Short, Detailed, Key points, Revision notes, Important topics."),
    ("3", "Quiz levels", "Easy, Medium and Hard."),
    ("150", "Pages per PDF", "Up to 150 pages in a single upload."),
)

_KEYWORDS: tuple[str, ...] = (
    "Study",
    "Grounded answers",
    "Page citations",
    "Roman Urdu",
    "Simple English",
    "Summaries",
    "Quiz",
    "Study mode",
    "Private by default",
)

_FEATURES: tuple[tuple[str, str, str], ...] = (
    (
        "01",
        "Grounded answers",
        "Cited by page, with an honest “not in your document” when your notes don’t contain it.",
    ),
    (
        "02",
        "Roman Urdu + Simple English",
        "Ask in English, Simple English or Roman Urdu and get the same grounded answer.",
    ),
    (
        "03",
        "Summaries",
        "Five modes: Short, Detailed, Key points, Revision notes and Important topics.",
    ),
    (
        "04",
        "Quiz + Study Mode",
        "Multiple-choice quizzes at three levels, plus Study Mode that tracks your "
        "topics and readiness.",
    ),
)

# Decorative photo thumbnails for the feature cards (Pexels, docs/CREDITS.md).
_FEATURE_IMAGES: dict[str, str] = {
    "01": "feat-01-grounds.webp",
    "02": "feat-02-language.webp",
    "03": "feat-03-summaries.webp",
    "04": "feat-04-quiz.webp",
}


def _field_error(message: str) -> None:
    """Inline field error with an icon so it is not colour-only (NFR-5)."""
    st.markdown(
        f'<p class="ph-field-error">{components.icon("warn", size=15)}'
        f"<span>{html.escape(message)}</span></p>",
        unsafe_allow_html=True,
    )


def _start_persistent_session(user_id: uuid.UUID) -> None:
    """Issue the 7-day login cookie (PRD §10.1 item 5, milestone M10).

    The cookie itself is written on the next run: this run ends in
    ``st.rerun()``, which would unmount the component that writes it (the
    browser cannot set a cookie from a detached iframe — it would silently
    fail). ``cookies.defer_session_token`` therefore queues it and
    ``cookies.apply_pending()`` writes it at the start of the next run
    (app/ui/cookies.py module docstring). Best-effort — if the ``sessions``
    table is unavailable, login still succeeds.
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


def _render_hero() -> None:
    """Section 1 — giant uppercase tagline, supporting sentence, HUD labels."""
    st.markdown(
        f"""
        <div class="ph-hero ph-reveal" data-stagger="0">
          {components.wordmark()}
          <p class="ph-hud" style="margin-top:1.25rem;">
            STUDY ASSISTANT / PDF / EN · SIMPLE EN · RO-UR
          </p>
          <h1>Upload.<br>Understand.<br>Test.<br>Pass.</h1>
          <span class="ph-blob ph-blob-1">
            <img class="ph-hero-photo"
                 src="/app/static/hero-bionic-hand.webp"
                 alt="A close-up of a bionic prosthetic hand waving in front of a blue-lit screen."
                 width="800" height="800" decoding="async">
          </span>
          <p class="ph-hero-sub">ParhoAI turns your own PDFs into a personal tutor —
          grounded answers with page numbers, summaries, quizzes and Roman Urdu
          explanations.</p>
          <p class="ph-hud ph-hud--lime">ACCESSIBLE BY DESIGN</p>
          <span class="ph-blob ph-blob-2" aria-hidden="true"></span>
          <span class="ph-blob ph-blob-3" aria-hidden="true"></span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_auth() -> None:
    """Section 1 (cont.) — the login/register form, beside a real feature list."""
    left, right = st.columns([1, 1], gap="large")

    with left:
        st.markdown(
            """
            <p class="ph-hud">WHAT YOU GET</p>
            <ul class="ph-auth-points">
              <li>Answers cited to the exact page they come from</li>
              <li>Honest “not in your document” when the answer isn’t there</li>
              <li>Roman Urdu, Simple English and English</li>
              <li>Summaries, quizzes and Study Mode from one PDF</li>
              <li>Private by default — your data stays in your account</li>
            </ul>
            """,
            unsafe_allow_html=True,
        )

    with right:
        notice = state.pop_auth_notice()
        if notice:
            st.info(notice)  # PRD §16 "session expired" row: redirect with info notice
        if st.session_state.get("auth_open_register"):
            # The closing CTA sets this flag: register becomes the first (selected)
            # tab. Default order stays ["Log in", "Register"] — tests pin the
            # input indices of that order.
            tab_register, tab_login = st.tabs(["Register", "Log in"])
            with tab_register:
                _render_register()
            with tab_login:
                _render_login()
        else:
            tab_login, tab_register = st.tabs(["Log in", "Register"])
            with tab_login:
                _render_login()
            with tab_register:
                _render_register()
        st.caption("Your document text is processed by an AI provider to answer your questions.")
        st.caption(
            "Passwords are stored only as bcrypt hashes. Your data is private to your account."
        )


def _render_numbers() -> None:
    """Section 2 — PARHOAI IN NUMBERS (values verified in code, see _NUMBERS)."""
    stats = "".join(
        f"""
        <div class="ph-stat">
          <div class="ph-stat-value">{value}</div>
          <div class="ph-stat-label">{html.escape(label)}</div>
          <p class="ph-stat-note">{html.escape(note)}</p>
        </div>
        """
        for value, label, note in _NUMBERS
    )
    st.markdown(
        f"""
        <section class="ph-section ph-reveal" data-stagger="1"
                 aria-labelledby="ph-numbers-h">
          <div class="ph-section-head">
            <h2 id="ph-numbers-h">ParhoAI in numbers</h2>
            <span class="ph-section-index">01 / Numbers</span>
          </div>
          <div class="ph-stats">{stats}</div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def _render_features() -> None:
    """Section 3 — HOW IT HELPS: four numbered feature blocks."""
    blocks = "".join(
        f"""
        <article class="ph-feature">
          <img class="ph-feature-thumb"
               src="/app/static/{_FEATURE_IMAGES[number]}"
               alt="" aria-hidden="true"
               width="240" height="240" loading="lazy" decoding="async">
          <span class="ph-feature-num">{number}</span>
          <h3 class="ph-feature-title">{html.escape(title)}</h3>
          <p>{html.escape(body)}</p>
        </article>
        """
        for number, title, body in _FEATURES
    )
    st.markdown(
        f"""
        <section class="ph-section ph-reveal" data-stagger="2"
                 aria-labelledby="ph-how-h">
          <div class="ph-section-head">
            <h2 id="ph-how-h">How it helps</h2>
            <span class="ph-section-index">02 / Features</span>
          </div>
          <div class="ph-features">{blocks}</div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def _render_marquee() -> None:
    """Section 4 — keyword marquee (decorative) + the same words as plain text."""
    items = "".join(f'<span class="ph-marquee-item">{html.escape(k)}</span>' for k in _KEYWORDS)
    track = (
        f'<div class="ph-marquee-group">{items}</div><div class="ph-marquee-group">{items}</div>'
    )
    static_line = " · ".join(html.escape(k) for k in _KEYWORDS)
    st.markdown(
        f"""
        <section class="ph-section ph-reveal" data-stagger="3"
                 aria-labelledby="ph-keywords-h">
          <div class="ph-section-head">
            <h2 id="ph-keywords-h">What ParhoAI does</h2>
            <span class="ph-section-index">03 / Keywords</span>
          </div>
          <div class="ph-marquee-window" role="region" aria-label="ParhoAI keywords"
               tabindex="0">
            <div class="ph-marquee-track" aria-hidden="true">{track}</div>
          </div>
          <p class="ph-keywords-static">{static_line}</p>
        </section>
        """,
        unsafe_allow_html=True,
    )


def _render_cta() -> None:
    """Section 5 — closing CTA that opens the register tab."""
    st.markdown(
        """
        <section class="ph-section ph-cta ph-reveal" data-stagger="4">
          <img class="ph-cta-bg"
               src="/app/static/cta-reading.webp"
               alt="" aria-hidden="true"
               width="1200" height="480" loading="lazy" decoding="async">
          <div class="ph-cta-body">
            <p class="ph-hud">READY WHEN YOU ARE</p>
            <h2>Upload your first PDF</h2>
            <p class="ph-cta-sub">Create an account and turn one document into grounded
            answers, summaries and quizzes.</p>
          </div>
        </section>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Create an account", type="primary", key="landing_cta"):
        st.session_state["auth_open_register"] = True
        st.rerun()


def _render_footer() -> None:
    """Section 6 — project name, repo, accessibility note, hackathon credit."""
    st.markdown(
        """
        <footer class="ph-footer ph-reveal" data-stagger="5">
          <div><strong>ParhoAI</strong> — personal AI study assistant</div>
          <div>
            <a href="https://github.com/kasd933d/parhoai" target="_blank"
               rel="noopener noreferrer">github.com/kasd933d/parhoai</a>
          </div>
          <p class="ph-footer-note">Accessibility: WCAG 2.2 AA contrast · keyboard
          navigation · visible focus · reduced motion · scalable text</p>
          <p class="ph-footer-note">Built for Hack4Service: AccessHack</p>
          <p class="ph-footer-note">
            <a href="https://github.com/kasd933d/parhoai/blob/main/docs/CREDITS.md"
               target="_blank" rel="noopener noreferrer">Photo credits</a>
          </p>
        </footer>
        """,
        unsafe_allow_html=True,
    )


def render_landing() -> None:
    """Full logged-out landing screen (PRD §11.3 A): hero → auth → proof → CTA."""
    _render_hero()
    _render_auth()
    _render_numbers()
    _render_features()
    _render_marquee()
    _render_cta()
    _render_footer()
