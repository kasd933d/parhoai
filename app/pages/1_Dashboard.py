"""Dashboard page (PRD §11.3 B).

Greeting + active document chip, 4 metric cards, quick-action cards,
recent activity, and the empty state with a 3-step how-it-works.
"""

from __future__ import annotations

import streamlit as st

from app.core.errors import ParhoError
from app.db.engine import session_scope
from app.db.repositories import quiz as quiz_repo
from app.services import document_service, study_service
from app.ui import components, state

st.set_page_config(page_title="Dashboard — ParhoAI", page_icon="🏠", layout="wide")

user_id = state.require_login()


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
    chip = (
        f'<span class="ph-chip">📄 {active_doc.filename}</span>' if active_doc else
        '<span class="ph-chip">No active document</span>'
    )
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;'
        f'flex-wrap:wrap;gap:8px;">'
        f'<h1 class="ph-page-title" style="margin:0;">{greeting} 👋</h1>{chip}</div>',
        unsafe_allow_html=True,
    )

    if not documents:
        _empty_dashboard()
        return

    # ---- Metric cards (PRD §11.3 B) ----
    with session_scope() as session:
        attempt_count = quiz_repo.count_attempts(session, user_id)
        avg_score = quiz_repo.average_score(session, user_id)

    readiness = 0.0
    if active_doc and active_doc.status == "ready":
        try:
            readiness = study_service.overview(user_id, active_doc.id).readiness
        except ParhoError:
            readiness = 0.0

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        components.metric_card("Documents", len(documents), "📚")
    with m2:
        components.metric_card("Quizzes taken", attempt_count, "🎯")
    with m3:
        components.metric_card("Average score", f"{avg_score:.0f}%" if avg_score else "—", "📈")
    with m4:
        components.metric_card("Readiness", f"{readiness:.0f}%", "🎓")

    # ---- Quick actions (cards, PRD §11.3 B) ----
    st.markdown("#### ⚡ Quick actions")
    actions = [
        ("📄", "Upload PDF", "Add new study material", "2_Documents.py"),
        ("💬", "Ask a question", "Grounded answers with citations", "3_Chat.py"),
        ("📝", "Summarize", "Short, detailed, revision notes", "4_Summaries.py"),
        ("❓", "Take a quiz", "MCQs from your document", "5_Quizzes.py"),
    ]
    if active_doc and active_doc.status == "ready":
        try:
            overview = study_service.overview(user_id, active_doc.id)
            if overview.next_topic:
                actions.append(
                    ("🎓", "Continue studying",
                     f"Next: {overview.next_topic.topic.name}", "6_Study_Mode.py")
                )
        except ParhoError:
            pass

    cols = st.columns(min(len(actions), 3))
    for i, (icon, title, sub, page) in enumerate(actions):
        with cols[i % len(cols)]:
            st.markdown(
                f'<div class="ph-card" style="min-height:96px;">'
                f'<div class="ph-action-icon">{icon}</div>'
                f'<div class="ph-action-title">{title}</div>'
                f'<div class="ph-action-sub">{sub}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button(f"{title} →", key=f"qa_{page}_{title}", use_container_width=True):
                st.switch_page(f"pages/{page}")

    # ---- Recent activity (last 5) ----
    st.markdown("#### 🕘 Recent activity")
    attempts = quiz_service_history()
    if not attempts:
        st.caption("No activity yet — upload a PDF and start asking questions!")
    for a in attempts[:5]:
        st.markdown(
            f'<span class="ph-chip">🎯 Quiz {a.score}/{a.total} · '
            f'{a.submitted_at.strftime("%d %b %H:%M")}</span> ',
            unsafe_allow_html=True,
        )


def quiz_service_history():  # type: ignore[no-untyped-def]
    """Attempts newest-first for the activity strip."""
    from app.services import quiz_service

    return quiz_service.history(user_id)


def _empty_dashboard() -> None:
    """Empty state: illustration + primary button + 3-step how-it-works (§11.3 B)."""
    components.empty_state(
        title="Upload your first PDF",
        message="ParhoAI turns your notes into a personal tutor — ask questions, "
                "get summaries, take quizzes.",
        icon="📚",
    )
    st.markdown(
        """
        <div class="ph-grid-3">
          <div class="ph-card"><div class="ph-action-icon">1️⃣</div>
            <div class="ph-action-title">Upload your PDF</div>
            <div class="ph-action-sub">Lecture notes, textbooks or past papers.</div></div>
          <div class="ph-card"><div class="ph-action-icon">2️⃣</div>
            <div class="ph-action-title">Ask anything</div>
            <div class="ph-action-sub">Answers cite the exact pages they come from.</div></div>
          <div class="ph-card"><div class="ph-action-icon">3️⃣</div>
            <div class="ph-action-title">Test yourself</div>
            <div class="ph-action-sub">Quizzes and revision notes track your progress.</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("⬆️ Upload your first PDF", type="primary", key="empty_upload"):
        st.switch_page("pages/2_Documents.py")


main()
