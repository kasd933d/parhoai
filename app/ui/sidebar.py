"""Custom sidebar: navigation, active-document selector, user footer (PRD §11.2).

Streamlit renders its own page menu; this adds the document selector and
account controls required by the PRD.
"""

from __future__ import annotations

import streamlit as st

from app.db.engine import session_scope
from app.db.repositories import documents as docs_repo
from app.ui import state


def render() -> None:
    """Render sidebar footer content: active document + user email + logout."""
    user_id = state.get_user_id()

    with st.sidebar:
        st.markdown('<div class="ph-brand">Parho<span>AI</span></div>', unsafe_allow_html=True)
        st.divider()

        # ---- Active document selector (PRD §11.2 footer) ----
        with session_scope() as session:
            docs = [d for d in docs_repo.list_documents(session, user_id) if d.status == "ready"]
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
        st.caption(f"👤 {state.get_user_email()}")
        if st.button("Logout", use_container_width=True, key="sidebar_logout"):
            state.logout()
