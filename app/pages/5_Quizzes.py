"""Quizzes page: setup → attempt → results → history (PRD §11.3 F, §8.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from html import escape

import streamlit as st

from app.core.errors import ParhoError
from app.core.types import LANGUAGE_LABELS, Difficulty, Style
from app.services import quiz_service
from app.ui import components, state

st.set_page_config(page_title="Quizzes — ParhoAI", page_icon="❓", layout="wide")

user_id = state.require_login()

DIFFICULTY_LABELS = {
    Difficulty.EASY: "Easy",
    Difficulty.MEDIUM: "Medium",
    Difficulty.HARD: "Hard",
    Difficulty.MIXED: "Mixed",
}


def main() -> None:
    """Render the Quizzes page with tab navigation (setup / history)."""
    components.brand_header("Quiz Generator")
    st.markdown('<h1 class="ph-page-title">Quizzes</h1>', unsafe_allow_html=True)

    tab_attempt, tab_history = st.tabs(["Take a quiz", "History"])

    with tab_attempt:
        _attempt_tab()
    with tab_history:
        _history_tab()


def _attempt_tab() -> None:
    """Setup card → attempt view → results (FR-QUIZ-1..7)."""
    document_id = state.get_active_document_id()
    if document_id is None:
        components.empty_state(
            title="No document selected",
            message="Choose a document to be quizzed on.",
            action_label="Go to My Documents",
            action_page="2_Documents.py",
            icon_name="quiz",
        )
        return

    # Resume an in-progress attempt after a rerun.
    if st.session_state.get("active_quiz_id"):
        _render_attempt()
        return

    # ---- Setup card ----
    st.markdown(
        '<div class="ph-card"><h2 style="margin-top:0;">Quiz setup</h2></div>',
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
    n = c1.selectbox("Questions", [5, 10, 15], key="quiz_n")
    difficulty_label = c2.selectbox(
        "Difficulty", list(DIFFICULTY_LABELS.values()), key="quiz_diff", index=3
    )
    difficulty = next(d for d, label in DIFFICULTY_LABELS.items() if label == difficulty_label)
    language_key = c3.selectbox(
        "Language",
        list(LANGUAGE_LABELS.keys()),
        format_func=lambda k: LANGUAGE_LABELS[k],
        key="quiz_lang",
        index=0,
    )

    # Topic focus from cached topics (FR-QUIZ-1).
    topic_options: dict[str, uuid.UUID | None] = {"All topics": None}
    try:
        from app.services.summary_service import get_topics

        topics = get_topics(user_id, document_id)
        for t in topics:
            topic_options[t.name] = t.id
    except ParhoError:
        st.caption("Topics unavailable yet — generating a whole-document quiz.")
    topic_name = c4.selectbox("Focus", list(topic_options.keys()), key="quiz_topic")
    topic_id = topic_options[topic_name]

    if st.button("Generate quiz", type="primary", key="gen_quiz"):
        style = Style(language=language_key)  # type: ignore[arg-type]
        try:
            with st.spinner(f"Writing {n} questions from your document…"):
                quiz = quiz_service.generate(
                    user_id,
                    document_id,
                    n=n,
                    difficulty=difficulty,
                    topic_id=topic_id,
                    style=style,
                )
            st.session_state["active_quiz_id"] = str(quiz.id)
            st.session_state["quiz_started_at"] = datetime.now(UTC).isoformat()
            st.session_state["quiz_answers"] = {}
            st.rerun()
        except ParhoError as exc:
            st.error(exc.user_message)
        except Exception:  # noqa: BLE001
            from app.core.logging import new_correlation_id

            st.error(f"Unexpected error (ref: {new_correlation_id()}). Please try again.")


def _render_attempt() -> None:
    """Single-page list attempt view with per-question navigation (FR-QUIZ-5)."""
    quiz_id = uuid.UUID(st.session_state["active_quiz_id"])
    try:
        quiz = quiz_service.get_quiz(user_id, quiz_id)
        questions = quiz_service.get_questions(user_id, quiz_id)
    except ParhoError as exc:
        st.error(exc.user_message)
        st.session_state.pop("active_quiz_id", None)
        return

    answers: dict[str, int | None] = st.session_state.setdefault("quiz_answers", {})

    # Results view once submitted.
    if st.session_state.get("submitted_attempt_id"):
        _render_results(uuid.UUID(st.session_state["submitted_attempt_id"]))
        return

    answered = sum(1 for q in questions if answers.get(str(q.id)) is not None)
    st.progress(answered / len(questions), text=f"Answered {answered} of {len(questions)}")
    st.caption(f"Quiz · {quiz.difficulty.title()} · {len(questions)} questions")

    for i, q in enumerate(questions, start=1):
        st.markdown(
            f'<div class="ph-card" style="margin-bottom:12px;">'
            f'<div class="ph-subtitle" style="font-size:.8rem;">Question {i} of {len(questions)}'
            f" · {q.difficulty.title()}</div>"
            f'<p style="margin:.3rem 0 .6rem;font-weight:600;">{i}. {q.question}</p></div>',
            unsafe_allow_html=True,
        )
        current = answers.get(str(q.id))
        opts = q.options

        def _option_label(idx: int, _opts: list[str] = opts) -> str:
            # Default arg binds the loop variable (ruff B023) and keeps the
            # one-argument signature st.radio's overload expects.
            return f"{chr(65 + idx)}. {_opts[idx]}"

        choice = st.radio(
            "Options",
            options=list(range(4)),
            format_func=_option_label,
            # None = no selection yet (Streamlit ≥1.54 clearable radio);
            # index=-1 raises StreamlitValueOutOfRangeError (bug #30, found live).
            index=current if current is not None else None,
            key=f"opt_{q.id}",
            label_visibility="collapsed",
        )
        if choice is not None:
            answers[str(q.id)] = choice

    c1, c2 = st.columns([1, 1])
    if c2.button("Submit quiz", type="primary", key="submit_quiz"):
        unanswered = [q for q in questions if answers.get(str(q.id)) is None]
        if unanswered and not st.session_state.get("submit_confirmed"):
            st.warning(
                f"{len(unanswered)} question(s) unanswered — they will be marked "
                "incorrect. Press Submit again to confirm."
            )
            st.session_state["submit_confirmed"] = True
            st.rerun()
        try:
            started = datetime.fromisoformat(st.session_state["quiz_started_at"])
            result = quiz_service.submit(user_id, quiz_id, answers, started_at=started)
            st.session_state["submitted_attempt_id"] = str(result.attempt.id)
            st.session_state.pop("submit_confirmed", None)
            components.toast_success("Quiz submitted!")
            st.rerun()
        except ParhoError as exc:
            st.error(exc.user_message)
    if c1.button("Discard quiz", key="discard_quiz"):
        for key in (
            "active_quiz_id",
            "quiz_answers",
            "quiz_started_at",
            "submitted_attempt_id",
            "submit_confirmed",
        ):
            st.session_state.pop(key, None)
        st.rerun()


def _render_results(attempt_id: uuid.UUID) -> None:
    """Score ring, percentage, per-topic bars, review list (FR-QUIZ-6)."""
    try:
        result = quiz_service.attempt_detail(user_id, attempt_id)
    except ParhoError as exc:
        st.error(exc.user_message)
        return

    percent = result.percent
    left, right = st.columns([1, 2])
    with left:
        st.markdown(components.progress_ring(percent, size=150), unsafe_allow_html=True)
        st.markdown(
            f"**Score: {result.score} / {result.total}**",
        )
        duration = (result.attempt.submitted_at - result.attempt.started_at).total_seconds()
        st.caption(f"{max(0, int(duration))} seconds")
    with right:
        st.markdown("## Per-topic breakdown")
        breakdown = quiz_service.topic_breakdown(result)
        for label, (correct, total) in breakdown.items():
            pct = correct / total * 100 if total else 0
            st.markdown(f"**{label}** — {correct}/{total}")
            components.progress_bar(pct, label=label)

    st.markdown("## Review")
    answer_by_q = {a.question_id: a for a in result.answers}
    for i, q in enumerate(result.questions, start=1):
        ans = answer_by_q.get(q.id)
        correct = ans is not None and ans.is_correct
        # Text prefix (not colour alone) marks the outcome of each question.
        verdict = "Correct" if correct else "Incorrect"
        with st.expander(f"{verdict} — {i}. {q.question}"):
            selected = ans.selected_index if ans else None
            for idx, opt in enumerate(q.options):
                marker = ""
                if idx == q.correct_index:
                    marker = " ✓ (correct)"
                elif selected == idx:
                    marker = " ← your answer"
                st.write(f"{chr(65 + idx)}. {opt}{marker}")
            st.caption(f"Explanation: {q.explanation}")
            if q.pages:
                st.caption("Sources: " + ", ".join(f"p. {p}" for p in q.pages))

    c1, c2, c3 = st.columns(3)
    if c1.button("Retake", key="retake"):
        st.session_state["active_quiz_id"] = str(result.attempt.quiz_id)
        st.session_state["quiz_answers"] = {}
        st.session_state["quiz_started_at"] = datetime.now(UTC).isoformat()
        st.session_state.pop("submitted_attempt_id", None)
        st.rerun()
    if c2.button("New quiz", key="new_quiz"):
        for key in (
            "active_quiz_id",
            "quiz_answers",
            "quiz_started_at",
            "submitted_attempt_id",
            "submit_confirmed",
        ):
            st.session_state.pop(key, None)
        st.rerun()
    if c3.button("Study weak topics", key="study_weak"):
        st.session_state["pending_page"] = "6_Study_Mode.py"
        st.switch_page("pages/6_Study_Mode.py")


def _history_tab() -> None:
    """Attempt history: table on wide screens, card list on mobile (FR-QUIZ-7, §11.4)."""
    rows_data = quiz_service.history_rows(user_id)
    if not rows_data:
        components.empty_state(
            title="No attempts yet",
            message="Generate a quiz and answer it — your scores will appear here.",
            icon_name="clock",
        )
        return

    rows = [
        {
            "Date": a.submitted_at.strftime("%d %b %Y %H:%M"),
            "Document": filename or "—",
            "Score": f"{a.score}/{a.total}",
            "Percent": f"{a.score / a.total * 100:.0f}%" if a.total else "—",
        }
        for a, filename in rows_data[:30]
    ]
    # Wide screens: the dataframe (PRD §11.4 hides it below 640px via CSS).
    st.dataframe(rows, use_container_width=True, hide_index=True)
    # Narrow screens: a custom card list, toggled by the same media query.
    # Filenames are user-controlled, so every value is HTML-escaped (SEC-8).
    cards = "".join(
        '<div class="ph-hist-card">'
        f'<span class="ph-hist-when">{escape(r["Date"])}</span>'
        f'<span class="ph-hist-doc">{escape(r["Document"])}</span>'
        f'<span class="ph-hist-score">{escape(r["Score"])} · {escape(r["Percent"])}</span>'
        "</div>"
        for r in rows
    )
    st.markdown(f'<div class="ph-mobile-cards">{cards}</div>', unsafe_allow_html=True)


main()
