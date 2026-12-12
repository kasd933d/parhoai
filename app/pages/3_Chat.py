"""Chat page — grounded Q&A with page citations (PRD §11.3 D, §8.3).

Header: document + language selector + style toggles + Clear chat.
Messages: source chips with expandable snippets, inline explain buttons.
"""

from __future__ import annotations

import html

import streamlit as st

from app.core.errors import ParhoError
from app.core.types import LANGUAGE_LABELS, Style
from app.services import chat_service
from app.ui import components, state

st.set_page_config(page_title="Chat — ParhoAI", page_icon="💬", layout="wide")

user_id = state.require_login()


def _style_controls() -> Style:
    """Language segmented control + step/examples toggles (FR-CHAT-6).

    The language chips get a full-width row of their own: the three labels
    need ~360px but a shared column only provides ~316px, which clipped them.
    """
    language = st.segmented_control(
        "Language",
        options=list(LANGUAGE_LABELS.keys()),
        format_func=lambda k: LANGUAGE_LABELS[k],
        default=st.session_state.get("chat_language", "english"),
        key="chat_language_ctrl",
    )
    if language:
        st.session_state["chat_language"] = language
    col1, col2, col3 = st.columns([2, 1, 1])
    steps = col1.toggle(
        "Step by step", key="chat_steps", value=st.session_state.get("chat_steps", False)
    )
    examples = col2.toggle(
        "With examples", key="chat_examples", value=st.session_state.get("chat_examples", False)
    )
    if col3.button("Clear chat", key="clear_chat"):
        st.session_state["confirm_clear"] = True

    return Style(
        language=st.session_state.get("chat_language", "english"),
        step_by_step=bool(steps),
        with_examples=bool(examples),
    )


def _render_message(turn) -> None:  # type: ignore[no-untyped-def]
    """Render one chat message; assistant messages get source chips (FR-CHAT-3)."""
    is_user = turn.role == "user"
    with st.chat_message("user" if is_user else "assistant"):
        st.markdown(turn.content)
        if not is_user and turn.sources:
            with st.expander("Sources"):
                for src in turn.sources:
                    page = src.get("page", "?")
                    snippet = str(src.get("snippet", ""))[:300]
                    st.markdown(f"**p. {page}** — {snippet}")


def _empty_state(document_id) -> None:  # type: ignore[no-untyped-def]
    """Suggested questions from topics, static fallback (PRD §11.3 D)."""
    st.markdown(
        f"""
        <div class="ph-empty">
          <div class="ph-empty-icon" aria-hidden="true">{components.icon("chat", size=34)}</div>
          <h2>Ask anything about your document</h2>
          <p>ParhoAI answers only from your PDF and cites the page numbers it used.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    questions = st.session_state.get("suggested_questions")
    if questions is None:
        with st.spinner("Preparing suggested questions…"):
            questions = chat_service.suggested_questions(user_id, document_id)
        st.session_state["suggested_questions"] = questions
    for i, q in enumerate(questions):
        if st.button(q, key=f"sugg_{i}", use_container_width=True):
            st.session_state["pending_question"] = q
            st.rerun()


def main() -> None:
    """Render the chat page."""
    components.brand_header("Chat with your document")
    st.markdown('<h1 class="ph-page-title">Chat</h1>', unsafe_allow_html=True)

    document_id = state.get_active_document_id()
    if document_id is None:
        components.empty_state(
            title="No document selected",
            message="Upload a PDF or choose one from My Documents first.",
            action_label="Go to My Documents",
            action_page="2_Documents.py",
            icon_name="chat",
        )
        return

    from app.services.document_service import get_document

    try:
        document = get_document(user_id, document_id)
    except ParhoError as exc:
        st.error(exc.user_message)
        return

    # ---- Header ----
    st.markdown(
        f'<div class="ph-card" style="display:flex;justify-content:space-between;'
        f'align-items:center;gap:8px;flex-wrap:wrap;">'
        f"<strong>{components.icon('doc', size=16)} "
        f"{html.escape(document.filename)}</strong>"
        f"{components.status_badge(document.status)}</div>",
        unsafe_allow_html=True,
    )

    if document.status != "ready":
        st.info("This document is still being processed — chat will unlock when it's ready.")
        return

    style = _style_controls()

    if st.session_state.get("confirm_clear"):
        st.warning("Clear this conversation? All messages will be deleted.")
        c1, c2 = st.columns(2)
        if c1.button("Yes, clear", key="confirm_clear_yes", type="primary"):
            session = chat_service.get_or_create_session(user_id, document_id)
            chat_service.clear(user_id, session.id)
            st.session_state.pop("confirm_clear", None)
            components.toast_success("Conversation cleared.")
            st.rerun()
        if c2.button("Cancel", key="confirm_clear_no"):
            st.session_state.pop("confirm_clear", None)
            st.rerun()

    # ---- Session + history ----
    try:
        chat_session = chat_service.get_or_create_session(user_id, document_id)
        history = chat_service.history(user_id, chat_session.id)
    except ParhoError as exc:
        st.error(exc.user_message)
        return

    # Reset suggestions when switching documents.
    if st.session_state.get("suggested_for") != str(document_id):
        st.session_state.pop("suggested_questions", None)
        st.session_state["suggested_for"] = str(document_id)

    if not history:
        _empty_state(document_id)
    else:
        for turn in history:
            _render_message(turn)

    # ---- Pending suggestion click ----
    pending = st.session_state.pop("pending_question", None)
    question = pending or st.chat_input("Ask anything about your document…")

    if not question:
        return
    if len(question) > 2000:
        st.error("Your message is too long (max 2,000 characters).")
        return

    # Render the user's message immediately.
    with st.chat_message("user"):
        st.markdown(question)

    # Prepare eagerly (FR-CHAT-8/§18.5 QA): setup errors surface here, before
    # any answer bubble exists; the answer then streams into the bubble.
    try:
        with st.spinner("Reading your document…"):
            stream = chat_service.ask_stream(user_id, chat_session.id, question, style)
    except ParhoError as exc:
        st.error(exc.user_message)
        if "busy" in exc.user_message.lower() or "reach" in exc.user_message.lower():
            if st.button("Retry", key="chat_retry"):
                st.rerun()
        return
    except Exception:  # noqa: BLE001
        from app.core.logging import new_correlation_id

        ref = new_correlation_id()
        st.error(f"Unexpected error (ref: {ref}). Please try again.")
        return

    # The assistant bubble opens only once there is a real answer to show —
    # a failed ask must not leave an empty container behind (§17/§18.5 QA).
    with st.chat_message("assistant"):
        try:
            st.write_stream(stream)
        except ParhoError as exc:
            # Mid-stream failure: nothing was persisted (FR-CHAT-8); partial
            # text disappears on the next rerun/history reload.
            st.error(exc.user_message)
            return
        except Exception:  # noqa: BLE001
            from app.core.logging import new_correlation_id

            ref = new_correlation_id()
            st.error(f"Unexpected error (ref: {ref}). Please try again.")
            return
    st.rerun()  # reload history so the persisted exchange renders uniformly


main()
