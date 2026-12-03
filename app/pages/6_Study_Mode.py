"""Study Mode page (PRD §11.3 G, §8.7).

Readiness ring + suggested-next card + topic grid with Explain / Revision Q&A /
Practice quiz actions + revision Q&A expanders.
"""

from __future__ import annotations

from datetime import UTC

import streamlit as st

from app.core.errors import ParhoError
from app.core.types import Difficulty, Style
from app.services import explain_service, quiz_service, study_service
from app.ui import components, state

st.set_page_config(page_title="Study Mode — ParhoAI", page_icon="🎓", layout="wide")

user_id = state.require_login()


def main() -> None:
    """Render Study Mode."""
    components.brand_header("Study Mode")
    st.markdown('<div class="ph-page-title">Study Mode</div>', unsafe_allow_html=True)

    document_id = state.get_active_document_id()
    if document_id is None:
        components.empty_state(
            title="No document selected",
            message="Choose a document to see its topics and progress.",
            action_label="Go to My Documents",
            action_page="2_Documents.py",
            icon="🎓",
        )
        return

    try:
        overview = study_service.overview(user_id, document_id)
    except ParhoError as exc:
        st.error(exc.user_message)
        return

    # ---- Top: readiness + suggested next (FR-STUDY-4) ----
    left, right = st.columns([1, 2])
    with left:
        st.markdown(components.progress_ring(overview.readiness, size=150),
                    unsafe_allow_html=True)
        st.caption("Document readiness")
    with right:
        if overview.next_topic:
            nt = overview.next_topic
            st.markdown(
                f'<div class="ph-card"><div class="ph-subtitle">Suggested next topic</div>'
                f'<h3 style="margin:.2rem 0;">{nt.topic.name}</h3>'
                f'<div class="ph-subtitle">{nt.pages_label} · {nt.status}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("▶️ Start", key="start_next", type="primary"):
                st.session_state["study_focus_topic"] = str(nt.topic.id)
                st.rerun()
        else:
            st.info("Answer a quiz to unlock study suggestions.")

    st.divider()

    # ---- Topic grid (FR-STUDY-1) ----
    if not overview.topics:
        st.info("Topics are generated once per document — they'll appear here shortly.")
        return

    st.markdown("#### Topics")
    for item in overview.topics:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{item.topic.name}**")
            c2.markdown(
                f'<span class="ph-badge {"ph-badge-success" if item.status == "Strong" else "ph-badge-warning" if item.status == "Getting there" else "ph-badge-danger" if item.status == "Needs work" else "ph-badge-muted"}">{item.status}</span>',
                unsafe_allow_html=True,
            )
            st.caption(f"{item.pages_label} · mastery {item.mastery * 100:.0f}%")
            components.progress_bar(item.mastery * 100, label=item.topic.name)

            a1, a2, a3 = st.columns(3)
            if a1.button("Explain", key=f"st_ex_{item.topic.id}", use_container_width=True):
                st.session_state["study_action"] = ("explain", str(item.topic.id))
                st.rerun()
            if a2.button("Revision Q&A", key=f"st_rev_{item.topic.id}",
                         use_container_width=True):
                st.session_state["study_action"] = ("revision", str(item.topic.id))
                st.rerun()
            if a3.button("Practice quiz", key=f"st_quiz_{item.topic.id}",
                         use_container_width=True):
                _start_topic_quiz(document_id, item.topic.id)

    _render_study_action(document_id)


def _start_topic_quiz(document_id, topic_id) -> None:  # type: ignore[no-untyped-def]
    """Generate a topic-focused quiz and jump to it (FR-STUDY-2)."""
    from datetime import datetime

    try:
        with st.spinner("Writing topic questions…"):
            quiz = quiz_service.generate(
                user_id, document_id, n=5, difficulty=Difficulty.MIXED, topic_id=topic_id
            )
        st.session_state["active_quiz_id"] = str(quiz.id)
        st.session_state["quiz_answers"] = {}
        st.session_state["quiz_started_at"] = datetime.now(UTC).isoformat()
        st.switch_page("pages/5_Quizzes.py")
    except ParhoError as exc:
        st.error(exc.user_message)


def _render_study_action(document_id) -> None:  # type: ignore[no-untyped-def]
    """Panel for Explain / Revision Q&A actions on the selected topic."""
    action = st.session_state.get("study_action")
    if not action:
        return
    kind, topic_id_raw = action
    topic = _find_topic(topic_id_raw)
    if topic is None:
        st.session_state.pop("study_action", None)
        return

    st.divider()
    st.markdown(f"### {topic.name}")
    if st.button("✖ Close", key="study_close"):
        st.session_state.pop("study_action", None)
        st.rerun()

    if kind == "explain":
        _explain_topic(topic)
    elif kind == "revision":
        _revision_qa(document_id, topic)


def _find_topic(topic_id: str):  # type: ignore[no-untyped-def]
    import uuid as _uuid

    from app.db.engine import session_scope
    from app.db.repositories import quiz as quiz_repo

    with session_scope() as session:
        return quiz_repo.get_topic(session, _uuid.UUID(topic_id))


def _explain_topic(topic) -> None:  # type: ignore[no-untyped-def]
    """Explain the topic via the document-grounded explanation service."""
    style_key = st.segmented_control(
        "Style",
        ["simple_english", "roman_urdu", "english"],
        format_func=lambda k: {"simple_english": "Simple English",
                               "roman_urdu": "Roman Urdu",
                               "english": "English"}[k],
        key="study_ex_style",
        default="simple_english",
    )
    if st.button("Explain now", key="study_ex_go", type="primary"):
        style = Style(language=style_key or "simple_english")
        try:
            with st.spinner("Explaining from your document…"):
                result = explain_service.explain(user_id, state.get_active_document_id(),
                                                 topic.name, style)
            st.session_state["study_ex_output"] = result.text
            st.session_state["study_ex_found"] = result.found
        except ParhoError as exc:
            st.error(exc.user_message)
    output = st.session_state.get("study_ex_output")
    if output:
        st.markdown(output)


def _revision_qa(document_id, topic) -> None:  # type: ignore[no-untyped-def]
    """Generate 5 revision Q&A pairs and show them as flip-style expanders."""
    if st.button("Generate 5 likely exam questions", key="study_rev_go", type="primary"):
        try:
            with st.spinner("Writing revision questions…"):
                pairs = study_service.revision_questions(user_id, document_id, topic)
            st.session_state["study_rev_pairs"] = [
                {"q": p.question, "a": p.answer, "pages": p.pages} for p in pairs
            ]
        except ParhoError as exc:
            st.error(exc.user_message)

    pairs = st.session_state.get("study_rev_pairs") or []
    if not pairs:
        st.caption("These are grounded in your document with page references.")
        return
    for i, pair in enumerate(pairs, start=1):
        with st.expander(f"Q{i}. {pair['q']}"):
            st.markdown(pair["a"])
            if pair["pages"]:
                st.caption("Pages: " + ", ".join(f"p. {p}" for p in pair["pages"]))


main()
