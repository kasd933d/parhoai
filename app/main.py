"""ParhoAI entrypoint — run with ``streamlit run app/main.py`` (PRD §19).

Responsibilities (M0): config check, logging, theming, and the auth gate that
protects every app page (PRD §10.1 step 4). Page routing uses ``st.navigation``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Streamlit (e.g. Community Cloud) puts only this script's folder on sys.path,
# not the repo root, so add it to make the ``app.*`` imports below work from
# any working directory.
_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from app.core.config import get_settings  # noqa: E402
from app.core.logging import get_logger, setup_logging  # noqa: E402
from app.ui.styles import STYLES_CSS, motion_css, text_size_css  # noqa: E402

setup_logging()
log = get_logger(__name__)

PAGES_DIR = Path(__file__).parent / "pages"

st.set_page_config(
    page_title="ParhoAI — Your Personal AI Study Assistant",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_styles() -> None:
    """Inject the shared design system once per run (PRD §11.1, SEC-8: static CSS only).

    The CSS lives in ``app/ui/styles.py`` — the single source for every page.
    ``text_size_css`` appends the Text size override and ``motion_css`` the
    Motion override (Settings → st.session_state); both are appended last so
    they win the cascade.
    """
    scale = st.session_state.get("ph_text_size", "Normal")
    motion = st.session_state.get("ph_motion")
    st.markdown(
        f"<style>{STYLES_CSS}{text_size_css(scale)}{motion_css(motion)}</style>",
        unsafe_allow_html=True,
    )


def _show_setup_error(message: str) -> None:
    """Owner-facing configuration error page — never leaks secret values (SEC-2)."""
    st.title("Setup required")
    st.error(message)
    st.info(
        "Copy `.env.example` to `.env` and fill in the required values, or set them in "
        "`.streamlit/secrets.toml` when deploying."
    )
    st.stop()


def main() -> None:
    """Render the app: config gate → auth gate → authenticated navigation."""
    settings = get_settings()
    _inject_styles()

    # Fail fast on missing production config (SEC-2) without printing values.
    if settings.is_production and not settings.llm_key_configured:
        _show_setup_error("AI provider is not configured. Set the API key in your environment.")

    # ---- Auth gate (PRD §10.1): unauthenticated visitors see Landing + Login ----
    from app.ui import auth_view, cookies, state  # deferred: keeps startup fast

    cookies.begin_run()  # entry script re-runs every rerun → per-run cookie reset
    cookies.apply_pending()  # cookie work queued by the previous login/logout run
    pages = [
        st.Page(str(PAGES_DIR / "1_Dashboard.py"), title="Dashboard", default=True),
        st.Page(str(PAGES_DIR / "2_Documents.py"), title="My Documents"),
        st.Page(str(PAGES_DIR / "3_Chat.py"), title="Chat"),
        st.Page(str(PAGES_DIR / "4_Summaries.py"), title="Summaries"),
        st.Page(str(PAGES_DIR / "5_Quizzes.py"), title="Quizzes"),
        st.Page(str(PAGES_DIR / "6_Study_Mode.py"), title="Study Mode"),
        st.Page(str(PAGES_DIR / "7_Settings.py"), title="Settings"),
    ]
    # Built (not run) before the gate so Streamlit's auto page menu is replaced
    # even for logged-out visitors — no app pages leak into the landing sidebar.
    nav = st.navigation(pages, position="sidebar")  # PRD §11.2: sidebar nav links

    if not state.is_authenticated():
        # M10 stretch: restore a persisted login from its cookie before
        # showing the landing page (PRD §10.1 item 5).
        state.restore_login_from_cookie()

    if not state.is_authenticated():
        # Landing has no app chrome: hide the sidebar nav Streamlit renders.
        st.markdown(
            "<style>section[data-testid='stSidebar']{display:none}</style>",
            unsafe_allow_html=True,
        )
        auth_view.render_landing()
        return

    # ---- Authenticated navigation (PRD §11.2) ----
    from app.ui import sidebar

    sidebar.render()
    nav.run()


if __name__ == "__main__":
    main()
