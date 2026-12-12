"""Dashboard page (PRD §11.3 B).

Greeting + active document chip, 4 metric cards, quick-action cards,
recent activity, and the empty state with a 3-step how-it-works.
"""

from __future__ import annotations

import html

import streamlit as st

from app.core.errors import ParhoError
from app.services import document_service, quiz_service, study_service
from app.ui import components, state

st.set_page_config(page_title="Dashboard — ParhoAI", page_icon="🏠", layout="wide")

user_id = state.require_login()


def _quick_action_card(num: str, title: str, sub: str, page: str, stagger: int) -> None:
    """Whole-card quick action: decorative card + exactly one real button.

    The card markup is ``aria-hidden`` (the button carries the accessible
    name), and CSS stretches that button across the whole card, so the card
    itself is one keyboard-focusable control with Enter/Space activation —
    no separate duplicate button underneath. Each pair renders in its own
    column so the overlay can never span two cards.
    """
    st.markdown(
        f'<div class="ph-card ph-action-card ph-reveal" data-stagger="{stagger}"'
        f' aria-hidden="true">'
        f'<span class="ph-action-num">{num}</span>'
        f'<div class="ph-action-title">{html.escape(title)}</div>'
        f'<div class="ph-action-sub">{html.escape(sub)}</div>'
        f'<span class="ph-action-arrow">→</span></div>',
        unsafe_allow_html=True,
    )
    if st.button(title, key=f"qa_{page}_{title}", use_container_width=True):
        st.switch_page(f"pages/{page}")


def main() -> None:
    """Render the Dashboard."""
    from datetime import datetime

    components.brand_header("Your Personal AI Study Assistant")

    documents = document_service.list_documents(user_id)
    active_id = state.get_active_document_id()

    # ---- Greeting + active document chip ----
    hour = datetime.now().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    active_doc = next((d for d in documents if d.id == active_id), None)
    # Filenames are user-controlled: HTML-escape before they enter markup (SEC-8).
    chip = (
        f'<span class="ph-chip">{components.icon("doc", size=14)}'
        f"{html.escape(active_doc.filename)}</span>"
        if active_doc
        else '<span class="ph-chip">No active document</span>'
    )
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;'
        f'flex-wrap:wrap;gap:8px;">'
        f'<h1 class="ph-page-title" style="margin:0;">{greeting}</h1>{chip}</div>',
        unsafe_allow_html=True,
    )

    if not documents:
        _empty_dashboard()
        return

    # ---- Metric cards (PRD §11.3 B) ----
    attempt_count, avg_score = quiz_service.stats(user_id)

    readiness = 0.0
    if active_doc and active_doc.status == "ready":
        try:
            readiness = study_service.overview(user_id, active_doc.id).readiness
        except ParhoError:
            readiness = 0.0

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        components.metric_card("Documents", len(documents), "doc", stagger=1)
    with m2:
        components.metric_card("Quizzes taken", attempt_count, "quiz", stagger=2)
    with m3:
        components.metric_card(
            "Average score", f"{avg_score:.0f}%" if avg_score else "—", "chart", stagger=3
        )
    with m4:
        components.metric_card("Readiness", f"{readiness:.0f}%", "cap", stagger=4)

    # ---- Quick actions (whole-card controls, PRD §11.3 B) ----
    st.markdown("## Quick actions")
    actions = [
        ("01", "Upload PDF", "Add new study material", "2_Documents.py"),
        ("02", "Ask a question", "Grounded answers with citations", "3_Chat.py"),
        ("03", "Summarize", "Short, detailed, revision notes", "4_Summaries.py"),
        ("04", "Take a quiz", "MCQs from your document", "5_Quizzes.py"),
    ]
    if active_doc and active_doc.status == "ready":
        try:
            overview = study_service.overview(user_id, active_doc.id)
            if overview.next_topic:
                actions.append(
                    (
                        "05",
                        "Continue studying",
                        f"Next: {overview.next_topic.topic.name}",
                        "6_Study_Mode.py",
                    )
                )
        except ParhoError:
            pass

    # Rows of three: one card+button pair per column keeps the CSS overlay
    # (one focusable control per card) from ever spanning two cards.
    for start in range(0, len(actions), 3):
        row = actions[start : start + 3]
        cols = st.columns(len(row))
        for i, (num, title, sub, page) in enumerate(row):
            with cols[i]:
                _quick_action_card(num, title, sub, page, start + i + 1)

    # ---- Recent activity (last 5) ----
    st.markdown("## Recent activity")
    attempts = quiz_service.history(user_id)
    if not attempts:
        st.caption("No activity yet — upload a PDF and start asking questions!")
    for a in attempts[:5]:
        st.markdown(
            f'<span class="ph-chip">{components.icon("quiz", size=14)}Quiz {a.score}/{a.total} · '
            f"{a.submitted_at.strftime('%d %b %H:%M')}</span> ",
            unsafe_allow_html=True,
        )


def _empty_dashboard() -> None:
    """Empty state: illustration + primary button + 3-step how-it-works (§11.3 B)."""
    components.empty_state(
        title="Upload your first PDF",
        message="ParhoAI turns your notes into a personal tutor — ask questions, "
        "get summaries, take quizzes.",
        icon_name="doc",
    )
    st.markdown(
        """
        <div class="ph-grid-3">
          <div class="ph-card"><span class="ph-action-num">01</span>
            <div class="ph-action-title">Upload your PDF</div>
            <div class="ph-action-sub">Lecture notes, textbooks or past papers.</div></div>
          <div class="ph-card"><span class="ph-action-num">02</span>
            <div class="ph-action-title">Ask anything</div>
            <div class="ph-action-sub">Answers cite the exact pages they come from.</div></div>
          <div class="ph-card"><span class="ph-action-num">03</span>
            <div class="ph-action-title">Test yourself</div>
            <div class="ph-action-sub">Quizzes and revision notes track your progress.</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Upload your first PDF", type="primary", key="empty_upload"):
        st.switch_page("pages/2_Documents.py")


main()
