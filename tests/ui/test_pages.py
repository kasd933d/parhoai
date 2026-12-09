"""AppTest smoke tests for the Streamlit UI (PRD §18.5, M8).

These run the real `app/main.py` and each page against the in-memory test DB
with fake providers — no network, no real API key.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.services import auth_service

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MAIN = str(PROJECT_ROOT / "app" / "main.py")
PAGES_DIR = PROJECT_ROOT / "app" / "pages"

PASSWORD = "Study2026"


@pytest.fixture()
def at() -> AppTest:
    """A fresh AppTest bound to app/main.py with a clean session."""
    test = AppTest.from_file(MAIN, default_timeout=30)
    test.run()
    assert not test.exception, f"app crashed on load: {[str(e.value) for e in test.exception]}"
    return test


@pytest.fixture()
def authed(at: AppTest) -> AppTest:
    """Log a real user in by writing the session-state keys the app reads."""
    user = auth_service.register(f"ui{uuid.uuid4().hex[:8]}@test.com", PASSWORD)
    at.session_state["user_id"] = str(user.id)
    at.session_state["user_email"] = user.email
    at.run()
    assert not at.exception, (
        f"app crashed when authenticated: {[str(e.value) for e in at.exception]}"
    )
    return at


def _labels(at: AppTest) -> list[str]:
    return [b.label for b in at.button]


def _text(at: AppTest) -> str:
    """Concatenate every text-bearing element AppTest exposes."""
    parts: list[str] = []
    for name in (
        "markdown",
        "title",
        "header",
        "subheader",
        "caption",
        "text",
        "warning",
        "info",
        "error",
        "code",
        "exception",
        "metric",
    ):
        try:
            block = getattr(at, name)
        except Exception:  # noqa: BLE001 - element type absent in this Streamlit version
            continue
        try:
            parts.extend(str(getattr(el, "value", el)) for el in block)
        except Exception:  # noqa: BLE001
            continue
    return " ".join(parts)


# --------------------------------------------------------------------------- #
# Auth gate (PRD §10.1)
# --------------------------------------------------------------------------- #
def test_landing_renders_login_and_register(at: AppTest) -> None:
    """Logged-out visitors get the landing page with both auth actions."""
    labels = _labels(at)
    assert "Log in" in labels
    assert "Create account" in labels


def test_landing_has_no_app_pages(at: AppTest) -> None:
    """No protected page content leaks before login (PRD §10.1)."""
    text = _text(at)
    assert "No document selected" not in text
    assert "Quiz Generator" not in text


def test_landing_discloses_ai_processing(at: AppTest) -> None:
    """NFR-4 privacy disclosure is visible before login (PRD §11.3 A)."""
    assert "processed by an AI provider" in _text(at)


def test_upload_screen_discloses_ai_processing(authed: AppTest) -> None:
    """NFR-4: the upload screen discloses AI processing and file retention."""
    test = _run_page("2_Documents.py", authed)
    text = _text(test)
    assert "processed by an AI provider" in text
    assert "original file is not stored after indexing" in text


def test_register_form_creates_session(at: AppTest) -> None:
    """Submitting the register form authenticates the session."""
    email = f"reg{uuid.uuid4().hex[:8]}@test.com"
    # Inputs 0-1 belong to the "Log in" tab, 2-4 to the "Register" tab.
    at.text_input[2].set_value(email)
    at.text_input[3].set_value(PASSWORD)
    at.text_input[4].set_value(PASSWORD)
    at.button[button_index(at, "Create account")].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state["user_id"] is not None
    assert at.session_state["user_email"] == email


def button_index(at: AppTest, label: str) -> int:
    """Index of the button carrying `label` (raises if missing)."""
    for i, b in enumerate(at.button):
        if b.label == label:
            return i
    raise AssertionError(f"no button labelled {label!r} in {[b.label for b in at.button]}")


# --------------------------------------------------------------------------- #
# Persistent login (PRD §10.1 item 5, milestone M10)
# --------------------------------------------------------------------------- #
def _session_row_count(user_id: str) -> int:
    from sqlalchemy import func, select

    from app.db.engine import session_scope
    from app.db.models import UserSession

    with session_scope() as session:
        return (
            session.scalar(
                select(func.count())
                .select_from(UserSession)
                .where(UserSession.user_id == uuid.UUID(user_id))
            )
            or 0
        )


def test_register_form_issues_persistent_session_row(at: AppTest) -> None:
    """Registering mints the server-side row behind the 7-day login cookie."""
    email = f"p{uuid.uuid4().hex[:8]}@test.com"
    at.text_input[2].set_value(email)
    at.text_input[3].set_value(PASSWORD)
    at.text_input[4].set_value(PASSWORD)
    at.button[button_index(at, "Create account")].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert _session_row_count(str(at.session_state["user_id"])) == 1


def test_login_form_issues_persistent_session_row(at: AppTest) -> None:
    """Logging in mints a session row too (same cookie path as register)."""
    email = f"lg{uuid.uuid4().hex[:8]}@test.com"
    auth_service.register(email, PASSWORD)
    at.text_input[0].set_value(email)
    at.text_input[1].set_value(PASSWORD)
    at.button[button_index(at, "Log in")].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state["user_id"] is not None
    assert _session_row_count(str(at.session_state["user_id"])) == 1


def test_valid_cookie_restores_login_on_load(at: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fresh load with a valid session cookie lands straight in the app.

    The cookie transport itself is browser-only (covered by tests/e2e); here
    the presented token is injected so the restore path — cookie read →
    session resolve → session-state login — runs end to end.
    """
    from app.services import session_service

    user = auth_service.register(f"rs{uuid.uuid4().hex[:8]}@test.com", PASSWORD)
    token = session_service.create_session(user.id)
    monkeypatch.setattr("app.ui.cookies.read_session_token", lambda: token)

    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state["user_id"] == str(user.id)
    assert "Log in" not in _labels(at), "the landing page must not show once restored"


def test_expired_cookie_shows_session_expired_notice(
    at: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PRD §16 'Session expired' row: redirect to login with an info notice."""
    monkeypatch.setattr("app.ui.cookies.read_session_token", lambda: "no-longer-valid")

    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state.get("user_id") is None
    assert "Your session expired. Please log in again." in _text(at)
    assert "Log in" in _labels(at)


def test_logout_revokes_persistent_session(at: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Logout clears session state AND deletes the server-side session row."""
    from app.services import session_service

    user = auth_service.register(f"lo{uuid.uuid4().hex[:8]}@test.com", PASSWORD)
    token = session_service.create_session(user.id)
    monkeypatch.setattr("app.ui.cookies.read_session_token", lambda: token)

    at.session_state["user_id"] = str(user.id)
    at.session_state["user_email"] = user.email
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert _session_row_count(str(user.id)) == 1

    next(b for b in at.sidebar.button if b.label == "Logout").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state.get("user_id") is None, "FR-AUTH-5: session state cleared"
    assert session_service.resolve_session(token) is None, "the session row must be revoked"
    assert "Log in" in _labels(at), "logout returns to the landing page"


# --------------------------------------------------------------------------- #
# Authenticated pages render without exceptions (PRD §18.5 manual QA)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "page",
    [
        "1_Dashboard.py",
        "2_Documents.py",
        "3_Chat.py",
        "4_Summaries.py",
        "5_Quizzes.py",
        "6_Study_Mode.py",
        "7_Settings.py",
    ],
)
def test_page_renders_when_logged_in(authed: AppTest, page: str) -> None:
    """Each protected page renders for an authenticated user with no document."""
    test = AppTest.from_file(str(PAGES_DIR / page), default_timeout=30)
    test.session_state["user_id"] = authed.session_state["user_id"]
    test.session_state["user_email"] = authed.session_state["user_email"]
    test.run()
    assert not test.exception, f"{page} raised: {[str(e.value) for e in test.exception]}"


def test_page_stops_when_logged_out(at: AppTest) -> None:
    """A protected page refuses to render without a session (FR-AUTH-6)."""
    test = AppTest.from_file(str(PAGES_DIR / "3_Chat.py"), default_timeout=30)
    test.run()
    assert not test.exception
    text = _text(test)
    assert "Please log in to continue." in text


# --------------------------------------------------------------------------- #
# Sidebar (PRD §11.2)
# --------------------------------------------------------------------------- #
def test_authenticated_sidebar_offers_logout(authed: AppTest) -> None:
    """Sidebar shows the account footer and a Logout control (PRD §11.2)."""
    labels = [b.label for b in authed.sidebar.button]
    assert "Logout" in labels


def test_dashboard_shows_stats(authed: AppTest) -> None:
    """Dashboard renders its stat tiles once the account has a document (M6)."""
    from app.db.engine import session_scope
    from app.db.models import Document
    from app.db.repositories import documents as docs_repo

    user_id = authed.session_state["user_id"]
    with session_scope() as session:
        docs_repo.create(
            session,
            Document(
                user_id=uuid.UUID(str(user_id)),
                filename="notes.pdf",
                file_hash="a" * 64,
                size_bytes=1024,
                page_count=3,
                char_count=600,
                status="ready",
            ),
        )
    authed.run()
    assert not authed.exception, [str(e.value) for e in authed.exception]
    text = _text(authed)
    assert "Quizzes taken" in text
    assert "Average score" in text
    assert "Documents" in text


# --------------------------------------------------------------------------- #
# Auth validation paths (FR-AUTH-1, FR-AUTH-4 — §17 inline errors)
# --------------------------------------------------------------------------- #
def test_login_wrong_password_shows_generic_error(at: AppTest) -> None:
    """Wrong password → the generic FR-AUTH-4 error, session stays logged out."""
    user = auth_service.register(f"bad{uuid.uuid4().hex[:6]}@test.com", PASSWORD)
    at.text_input[0].set_value(user.email)
    at.text_input[1].set_value("WrongPassword1")
    at.button[button_index(at, "Log in")].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state.to_dict().get("user_id") is None
    assert "Invalid email or password" in _text(at)


def test_login_form_authenticates_existing_user(at: AppTest) -> None:
    """Correct credentials on the landing form log the user in (FR-AUTH-5)."""
    user = auth_service.register(f"ok{uuid.uuid4().hex[:6]}@test.com", PASSWORD)
    at.text_input[0].set_value(user.email)
    at.text_input[1].set_value(PASSWORD)
    at.button[button_index(at, "Log in")].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state.to_dict().get("user_id") == str(user.id)
    assert at.session_state.to_dict().get("user_email") == user.email


def test_register_password_mismatch_shows_inline_error(at: AppTest) -> None:
    """Mismatched confirm password → inline error, no account created (FR-AUTH-1)."""
    at.text_input[2].set_value(f"mm{uuid.uuid4().hex[:6]}@test.com")
    at.text_input[3].set_value(PASSWORD)
    at.text_input[4].set_value("DifferentPass1")
    at.button[button_index(at, "Create account")].click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert at.session_state.to_dict().get("user_id") is None
    assert "Passwords do not match." in _text(at)


# --------------------------------------------------------------------------- #
# Pages with a ready document (M8 flows — no AI is called on render)
# --------------------------------------------------------------------------- #
def _ready_document(user_id: uuid.UUID) -> uuid.UUID:
    """Insert a ready document row directly (upload/AI covered in integration)."""
    from app.db.engine import session_scope
    from app.db.models import Document
    from app.db.repositories import documents as docs_repo

    with session_scope() as session:
        doc = docs_repo.create(
            session,
            Document(
                user_id=user_id,
                filename="notes.pdf",
                file_hash=uuid.uuid4().hex * 2,
                size_bytes=1024,
                page_count=3,
                char_count=600,
                status="ready",
            ),
        )
        return doc.id


def _seed_topics(document_id: uuid.UUID) -> None:
    """Cache two topics so topic-aware pages skip their AI generation path."""
    from app.db.engine import session_scope
    from app.db.models import Topic
    from app.db.repositories import quiz as quiz_repo

    with session_scope() as session:
        quiz_repo.replace_topics(
            session,
            document_id,
            [
                Topic(
                    document_id=document_id,
                    name="Photosynthesis",
                    page_start=1,
                    page_end=2,
                    importance=5,
                ),
                Topic(
                    document_id=document_id,
                    name="Cell structure",
                    page_start=2,
                    page_end=3,
                    importance=4,
                ),
            ],
        )


def _run_page(page: str, authed: AppTest, active_doc: uuid.UUID | None = None) -> AppTest:
    """Run one page file with the authenticated session (± active document)."""
    test = AppTest.from_file(str(PAGES_DIR / page), default_timeout=30)
    test.session_state["user_id"] = authed.session_state["user_id"]
    test.session_state["user_email"] = authed.session_state["user_email"]
    if active_doc is not None:
        test.session_state["active_document_id"] = str(active_doc)
    test.run()
    assert not test.exception, f"{page} raised: {[str(e.value) for e in test.exception]}"
    return test


def test_documents_page_lists_ready_document(authed: AppTest) -> None:
    """Document card shows name, badge and its action buttons (PRD §11.3 C)."""
    _ready_document(uuid.UUID(str(authed.session_state["user_id"])))
    test = _run_page("2_Documents.py", authed)
    text = _text(test)
    assert "1 document(s)" in text
    assert "notes.pdf" in text
    assert "Ready" in text
    labels = [b.label for b in test.button]
    assert "Open" in labels
    assert "Set active" in labels
    assert "🗑 Delete" in labels


def test_documents_page_set_active_selects_document(authed: AppTest) -> None:
    """Clicking 'Set active' stores the selection for every other page."""
    doc_id = _ready_document(uuid.UUID(str(authed.session_state["user_id"])))
    test = _run_page("2_Documents.py", authed)
    test.button[button_index(test, "Set active")].click()
    test.run()
    assert not test.exception, [str(e.value) for e in test.exception]
    assert test.session_state["active_document_id"] == str(doc_id)


def test_sidebar_offers_active_document_selector(authed: AppTest) -> None:
    """Sidebar carries the active-document selector (PRD §11.2)."""
    _ready_document(uuid.UUID(str(authed.session_state["user_id"])))
    authed.run()
    assert not authed.exception, [str(e.value) for e in authed.exception]
    selectors = [s for s in authed.sidebar.selectbox if s.label == "Active document"]
    assert selectors, "sidebar must offer the active-document selector (PRD §11.2)"
    assert "notes.pdf" in selectors[0].options


def test_chat_page_serves_static_suggestions_without_ai(authed: AppTest) -> None:
    """Chat with a fresh doc renders and falls back to static suggestions."""
    doc_id = _ready_document(uuid.UUID(str(authed.session_state["user_id"])))
    test = _run_page("3_Chat.py", authed, doc_id)
    text = _text(test)
    assert "notes.pdf" in text
    assert "Ask anything about your document" in text
    labels = [b.label for b in test.button]
    assert "Summarize this document" in labels
    assert "🗑 Clear chat" in labels


def test_chat_failed_ask_shows_error_without_empty_bubble(
    authed: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """§17/FR-CHAT-8: a failed ask shows the safe error, no empty assistant bubble.

    Regression (QA bug): the assistant ``st.chat_message`` used to open before
    ``ask()``, so an AI failure left an empty container on the page.
    """
    from app.core.errors import AIUnavailableError

    user_id = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(user_id)

    class _FailingEmbedder:
        name = "fake"
        dimensions = 8

        def embed_query(self, text: str) -> list[float]:  # noqa: ARG002
            raise AIUnavailableError()

        def embed_documents(self, texts: list[str]) -> list[list[float]]:  # noqa: ARG002
            raise AIUnavailableError()

    monkeypatch.setattr("app.services.chat_service.get_embedder", lambda: _FailingEmbedder())

    test = _run_page("3_Chat.py", authed, doc_id)
    test.chat_input[0].set_value("What is photosynthesis?")
    test.run()
    assert not test.exception, [str(e.value) for e in test.exception]
    # The verbatim §17 message reaches the user…
    assert "Couldn't reach the AI service. Check your connection and try again." in _text(test)
    # …and no empty assistant container is left behind.
    empty = [m for m in test.chat_message if m.name == "assistant" and not m.children]
    assert not empty, "a failed ask must not render an empty assistant bubble"


def test_chat_streamed_ask_renders_answer_and_history(
    authed: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-CHAT-9/M10: the answer streams into the bubble and persists.

    The page ends with ``st.rerun()``, so the final tree re-renders the
    exchange from history — the streamed text must survive that reload.
    """
    from app.ai.rag.retriever import RetrievedChunk
    from tests.conftest import FakeEmbedder, FakeStreamingLLM

    user_id = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(user_id)

    llm = FakeStreamingLLM()
    monkeypatch.setattr("app.services.chat_service.get_llm", lambda: llm)
    monkeypatch.setattr("app.services.chat_service.get_embedder", lambda: FakeEmbedder())
    chunk = RetrievedChunk(
        chunk_id="stream-c1",
        page_start=1,
        page_end=1,
        text="Photosynthesis is how plants make food from sunlight.",
        score=0.9,
    )
    monkeypatch.setattr("app.services.chat_service.retrieve", lambda *a, **k: [chunk])

    test = _run_page("3_Chat.py", authed, doc_id)
    test.chat_input[0].set_value("What is photosynthesis?")
    test.run()
    assert not test.exception, [str(e.value) for e in test.exception]
    assert llm.stream_calls, "the chat page must use the streaming provider (FR-CHAT-9)"
    text = _text(test)
    assert "Plants make food using sunlight. [p.1]" in text
    assert "What is photosynthesis?" in text  # user turn re-rendered from history
    # Sources survived the post-stream rerun (FR-CHAT-3).
    assert "Sources" in text or any("Sources" in str(e) for e in getattr(test, "expander", []))
    # No leftover empty bubble from the streaming container.
    empty = [m for m in test.chat_message if m.name == "assistant" and not m.children]
    assert not empty


def test_chat_mid_stream_failure_shows_error_and_persists_nothing(
    authed: AppTest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-CHAT-8: a provider dying mid-stream shows §17, saves nothing."""
    from app.ai.rag.retriever import RetrievedChunk
    from tests.conftest import FakeEmbedder, FakeStreamingLLM

    user_id = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(user_id)

    llm = FakeStreamingLLM(deltas=["partial ", "answer [p.1]"])
    llm.fail_after = 1  # second delta raises AIUnavailableError
    monkeypatch.setattr("app.services.chat_service.get_llm", lambda: llm)
    monkeypatch.setattr("app.services.chat_service.get_embedder", lambda: FakeEmbedder())
    chunk = RetrievedChunk(
        chunk_id="stream-c1", page_start=1, page_end=1, text="Plants use sunlight.", score=0.9
    )
    monkeypatch.setattr("app.services.chat_service.retrieve", lambda *a, **k: [chunk])

    test = _run_page("3_Chat.py", authed, doc_id)
    test.chat_input[0].set_value("What is photosynthesis?")
    test.run()
    assert not test.exception, [str(e.value) for e in test.exception]
    assert "Couldn't reach the AI service. Check your connection and try again." in _text(test)

    from app.services import chat_service

    session = chat_service.get_or_create_session(user_id, doc_id)
    assert chat_service.history(user_id, session.id) == [], (
        "a mid-stream failure must not persist the exchange"
    )


def test_summaries_page_offers_generation_controls(authed: AppTest) -> None:
    """Summaries page exposes mode/length/language + Generate (FR-SUM-1..4)."""
    doc_id = _ready_document(uuid.UUID(str(authed.session_state["user_id"])))
    test = _run_page("4_Summaries.py", authed, doc_id)
    labels = [b.label for b in test.button]
    assert "✨ Generate" in labels
    assert "🔁 Regenerate (bypass cache)" in labels
    assert "Pick a mode" in _text(test)
    keys = {s.key for s in test.selectbox}
    assert {"sum_mode", "sum_length", "sum_lang"} <= keys


def test_quizzes_page_offers_topic_focus(authed: AppTest) -> None:
    """Quizzes setup lists cached topics as focus options (FR-QUIZ-1)."""
    uid = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(uid)
    _seed_topics(doc_id)
    test = _run_page("5_Quizzes.py", authed, doc_id)
    text = _text(test)
    assert "Quiz setup" in text
    assert "No attempts yet" in text
    focus = next(s for s in test.selectbox if s.key == "quiz_topic")
    assert "Photosynthesis" in focus.options
    assert "🎲 Generate quiz" in [b.label for b in test.button]


def test_quiz_history_renders_mobile_card_list(authed: AppTest) -> None:
    """§11.4: history renders the table **and** the <640px card list (FR-QUIZ-7).

    The CSS media query swaps them; both must exist in the DOM for the swap
    to work, and the card values must be HTML-escaped (filenames are
    user-controlled — SEC-8).
    """
    from app.db.engine import session_scope
    from app.db.models import Quiz, QuizQuestion
    from app.services import quiz_service

    uid = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(uid)
    with session_scope() as session:
        quiz = Quiz(user_id=uid, document_id=doc_id, difficulty="mixed", language="en")
        session.add(quiz)
        session.flush()
        session.add(
            QuizQuestion(
                quiz_id=quiz.id,
                position=0,
                question="What is 2+2?",
                options=["3", "4", "5", "6"],
                correct_index=1,
                explanation="Basic arithmetic.",
                pages=[1],
                difficulty="easy",
            )
        )
        quiz_id = str(quiz.id)
    quiz_service.submit(uid, uuid.UUID(quiz_id), {})  # unanswered → 0/1 attempt

    test = _run_page("5_Quizzes.py", authed, doc_id)
    html = " ".join(str(m.value) for m in test.markdown)
    assert "ph-mobile-cards" in html, "mobile card list must be rendered (§11.4)"
    assert html.count("ph-hist-card") >= 1
    assert "notes.pdf" in html, "the card must show the document name"
    assert "0/1" in html, "the card must show the score"


def test_quiz_attempt_view_renders_with_no_answers_selected(authed: AppTest) -> None:
    """Bug #30 (found live 8 Dec 2026): the attempt view crashed before any answer.

    ``st.radio(index=-1)`` raises ``StreamlitValueOutOfRangeError`` on
    Streamlit 1.67; the no-selection default is ``index=None``. Render the
    attempt view with an empty answers dict and assert it comes up clean.
    """
    from datetime import UTC, datetime

    from app.db.engine import session_scope
    from app.db.models import Quiz, QuizQuestion

    uid = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(uid)
    with session_scope() as session:
        quiz = Quiz(user_id=uid, document_id=doc_id, difficulty="easy", language="en")
        session.add(quiz)
        session.flush()
        session.add(
            QuizQuestion(
                quiz_id=quiz.id,
                position=0,
                question="What is 2+2?",
                options=["3", "4", "5", "6"],
                correct_index=1,
                explanation="Basic arithmetic.",
                pages=[1],
                difficulty="easy",
            )
        )
        quiz_id = str(quiz.id)

    test = AppTest.from_file(str(PAGES_DIR / "5_Quizzes.py"), default_timeout=30)
    test.session_state["user_id"] = str(uid)
    test.session_state["user_email"] = authed.session_state["user_email"]
    test.session_state["active_document_id"] = str(doc_id)
    test.session_state["active_quiz_id"] = quiz_id
    test.session_state["quiz_answers"] = {}
    test.session_state["quiz_started_at"] = datetime.now(UTC).isoformat()
    test.run()
    assert not test.exception, (
        f"attempt view crashed with no answers selected: {[str(e.value) for e in test.exception]}"
    )
    html = " ".join(str(m.value) for m in test.markdown)
    assert "Question 1 of 1" in html
    assert len(test.radio) == 1  # the options radio renders, unselected
    assert not test.radio[0].value  # index=None → empty state, not a crash


def test_study_mode_renders_readiness_and_topics(authed: AppTest) -> None:
    """Study Mode shows readiness ring + topic grid from cached topics (FR-STUDY-1)."""
    uid = uuid.UUID(str(authed.session_state["user_id"]))
    doc_id = _ready_document(uid)
    _seed_topics(doc_id)
    test = _run_page("6_Study_Mode.py", authed, doc_id)
    text = _text(test)
    assert "Document readiness" in text
    assert "Suggested next topic" in text
    assert "Photosynthesis" in text
    labels = [b.label for b in test.button]
    assert "▶️ Start" in labels
    assert "Explain" in labels
    assert "Revision Q&A" in labels
    assert "Practice quiz" in labels


def test_settings_save_preferences_persists(authed: AppTest) -> None:
    """Save preferences writes theme/language/difficulty to the DB (PRD §8.8)."""
    from app.db.engine import session_scope
    from app.db.repositories import users as users_repo

    uid = uuid.UUID(str(authed.session_state["user_id"]))
    test = _run_page("7_Settings.py", authed)
    theme = next(s for s in test.selectbox if s.key == "set_theme")
    theme.select("dark")
    next(b for b in test.button if b.key == "save_prefs").click()
    test.run()
    assert not test.exception, [str(e.value) for e in test.exception]
    with session_scope() as session:
        saved = users_repo.get_settings(session, uid)
    assert saved is not None
    assert saved.theme == "dark"
