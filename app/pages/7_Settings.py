"""Settings page (PRD §11.3 H, §8.8).

Profile (read-only), preferences (theme/language/difficulty), data controls
(delete documents, delete account with typed "DELETE"), usage counts, About.
"""

from __future__ import annotations

import streamlit as st

from app.core.config import get_settings
from app.core.types import LANGUAGE_LABELS
from app.services import auth_service, document_service, quiz_service, rate_limit_service
from app.ui import components, state, styles

st.set_page_config(page_title="Settings — ParhoAI", page_icon="⚙️", layout="wide")

user_id = state.require_login()
settings = get_settings()


def main() -> None:
    """Render the Settings page."""
    components.brand_header("Account and preferences")
    st.markdown('<h1 class="ph-page-title">Settings</h1>', unsafe_allow_html=True)

    _profile()
    st.divider()
    _preferences()
    st.divider()
    _data_section()
    st.divider()
    _about()


def _profile() -> None:
    """Read-only profile info."""
    st.markdown("## Profile")
    st.text_input("Email", value=state.get_user_email(), disabled=True, key="profile_email")


def _preferences() -> None:
    """Theme, default language, default quiz difficulty (PRD §8.8)."""
    st.markdown("## Preferences")

    # Text size (Normal / Large / Extra large) scales --ph-text-scale in CSS.
    # Kept in st.session_state on purpose: user_settings has no column for it,
    # so persisting would require a schema migration.
    st.radio(
        "Text size",
        options=list(styles.TEXT_SIZE_SCALES),
        key="ph_text_size",
        horizontal=True,
    )
    st.caption("Text size applies to this browser session only — it is not saved to your account.")

    # Motion (Full / Reduced) appends a kill switch after the stylesheet —
    # session-only for the same reason as Text size (no schema migration).
    st.radio(
        "Motion",
        options=list(styles.MOTION_CHOICES),
        key="ph_motion",
        horizontal=True,
    )
    st.caption(
        "Reduced motion switches every animation off for this browser session. "
        "Your system's reduced-motion preference is always respected either way."
    )

    current = auth_service.get_preferences(user_id)
    theme = current.theme if current else "system"
    language = current.default_language if current else "simple_english"
    difficulty = current.default_difficulty if current else "mixed"

    c1, c2, c3 = st.columns(3)
    new_theme = c1.selectbox(
        "Theme",
        ["system", "light", "dark"],
        index=["system", "light", "dark"].index(theme),
        key="set_theme",
        format_func=lambda v: {"system": "System", "light": "Light", "dark": "Dark"}[v],
    )
    new_lang = c2.selectbox(
        "Default answer language",
        list(LANGUAGE_LABELS.keys()),
        index=list(LANGUAGE_LABELS.keys()).index(language) if language in LANGUAGE_LABELS else 0,
        format_func=lambda k: LANGUAGE_LABELS[k],
        key="set_lang",
    )
    new_diff = c3.selectbox(
        "Default quiz difficulty",
        ["easy", "medium", "hard", "mixed"],
        index=["easy", "medium", "hard", "mixed"].index(difficulty),
        key="set_diff",
    )
    if st.button("Save preferences", type="primary", key="save_prefs"):
        auth_service.save_preferences(
            user_id,
            theme=new_theme,
            default_language=new_lang,
            default_difficulty=new_diff,
        )
        components.toast_success("Preferences saved.")


def _data_section() -> None:
    """Usage counts + destructive data controls (with confirmations)."""
    st.markdown("## Data & usage")

    quota = rate_limit_service.remaining_quota(user_id)
    doc_count = document_service.count_documents(user_id)
    attempt_count, _avg = quiz_service.stats(user_id)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Documents", doc_count)
    c2.metric("Quizzes taken", attempt_count)
    c3.metric("AI calls (10 min)", f"{quota['used_10_min']}/{settings.ai_requests_per_10_min}")
    c4.metric("AI calls today", f"{quota['used_today']}/{settings.ai_requests_per_day}")

    st.caption(
        f"Remaining quota: **{quota['per_10_min']}** calls in the next 10 minutes, "
        f"**{quota['per_day']}** today."
    )

    st.markdown("## Danger zone")
    if st.button("Delete all my documents", key="del_docs"):
        st.session_state["confirm_del_docs"] = True
    if st.session_state.get("confirm_del_docs"):
        st.warning("This permanently deletes ALL your documents, chats, quizzes and progress.")
        d1, d2 = st.columns(2)
        if d1.button("Yes, delete everything", key="del_docs_yes", type="primary"):
            document_service.delete_all_documents(user_id)
            state.set_active_document(None)
            st.session_state.pop("confirm_del_docs", None)
            components.toast_success("All documents deleted.")
            st.rerun()
        if d2.button("Cancel", key="del_docs_no"):
            st.session_state.pop("confirm_del_docs", None)
            st.rerun()

    if st.button("Delete account", key="del_account"):
        st.session_state["confirm_del_account"] = True
    if st.session_state.get("confirm_del_account"):
        st.error("This deletes your account and ALL data permanently. This cannot be undone.")
        typed = st.text_input('Type "DELETE" to confirm', key="del_account_confirm")
        a1, a2 = st.columns(2)
        if a1.button(
            "Permanently delete my account",
            key="del_account_yes",
            type="primary",
            disabled=typed != "DELETE",
        ):
            auth_service.delete_account(user_id)
            state.logout()
        if a2.button("Cancel", key="del_account_no"):
            st.session_state.pop("confirm_del_account", None)
            st.rerun()


def _about() -> None:
    """About box: version, provider/model (read-only, set by env — §8.8)."""
    st.markdown("## About")
    from app import __version__

    st.markdown(
        f"""
        - **ParhoAI version:** {__version__}
        - **LLM provider:** `{settings.llm_provider}` (model set by environment)
        - **Embeddings:** `{settings.embedding_provider}`
        - **AI requests limit:** {settings.ai_requests_per_10_min} / 10 min,
          {settings.ai_requests_per_day} / day per user
        """
    )
    st.caption(
        "Document text is processed by the AI provider to answer your questions "
        "(privacy notice, PRD NFR-4)."
    )


main()
