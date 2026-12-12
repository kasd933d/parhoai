"""Custom sidebar: navigation, active-document selector, user footer (PRD §11.2).

Streamlit renders its own page menu; this adds the document selector and
account controls required by the PRD. The ParhoAI wordmark is rendered here
once (CSS pins it to the top of the sidebar) — page headers show no copy.
"""

from __future__ import annotations

import html

import streamlit as st

from app.services import document_service
from app.ui import components, state


def render() -> None:
    """Render sidebar footer content: active document + user email + logout."""
    user_id = state.get_user_id()

    with st.sidebar:
        st.markdown(
            '<div class="ph-brand ph-side-brand">Parho<span>AI</span></div>',
            unsafe_allow_html=True,
        )
        st.divider()

        # ---- Active document selector (PRD §11.2 footer) ----
        docs = [d for d in document_service.list_documents(user_id) if d.status == "ready"]
        if docs:
            options = {f"{d.filename}": d.id for d in docs}
            labels = list(options.keys())
            current_id = state.get_active_document_id()
            current_label = next((k for k, v in options.items() if v == current_id), labels[0])
            choice = st.selectbox("Active document", labels, index=labels.index(current_label))
            if options[choice] != current_id:
                state.set_active_document(options[choice])
        else:
            st.caption("No documents yet — upload one from My Documents.")

        st.divider()
        st.markdown(
            f'<p class="ph-side-user">{components.icon("user", size=15)}'
            f"<span>{html.escape(state.get_user_email() or '')}</span></p>",
            unsafe_allow_html=True,
        )
        if st.button("Logout", use_container_width=True, key="sidebar_logout"):
            # Reset the landing CTA flag so the next visit shows the default
            # ["Log in", "Register"] tab order again.
            st.session_state.pop("auth_open_register", None)
            state.logout()
