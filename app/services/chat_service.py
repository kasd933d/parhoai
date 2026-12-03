"""Grounded chat service — the RAG orchestration core (PRD §8.3, §13.4–13.6).

Per question:
1. Load last N=6 messages (ownership checked)
2. Rewrite follow-ups into a standalone query (skipped on first message)
3. Embed query → retrieve top-k → relevance gate
4. Below gate → not-found template (no LLM answer call, FR-CHAT-4)
5. Else → grounded prompt → LLM → validate citations ⊆ retrieved pages
6. Persist user + assistant messages + sources (failed calls are never saved)
"""

from __future__ import annotations

import re
import uuid

from pydantic import BaseModel

from app.ai.factory import get_embedder, get_llm
from app.ai.prompts import chat as chat_prompts
from app.ai.rag import citations as citation_utils
from app.ai.rag.retriever import retrieve, to_citations
from app.core.errors import (
    EmptyAIResponseError,
    InputTooLongError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.core.types import ChatAnswer, Style
from app.db.engine import session_scope
from app.db.models import ChatSession
from app.db.repositories import chat as chat_repo
from app.services import rate_limit_service

log = get_logger(__name__)

#: Max question length (SEC-7).
MAX_QUESTION_CHARS = 2000
#: Conversation context window (FR-CHAT-5).
HISTORY_LIMIT = 6
#: Greetings handled locally without retrieval (PRD §10.3).
_GREETING = re.compile(
    r"^(hi|hii+|hello+|hey|salam|salam alaikum|asalam o alaikum|assalam|yo|hlo)[.!?\s]*$",
    re.IGNORECASE,
)
_GREETING_REPLY = (
    "Hi! 👋 I'm ParhoAI, your study tutor for this document. "
    "Try asking things like:\n"
    "- “What are the main topics in these notes?”\n"
    "- “Explain <a topic> in simple words”\n"
    "- “Quiz me on chapter 1”"
)
#: App-help questions answered with static UI help (PRD §10.3 — not AI).
_APP_HELP = re.compile(
    r"^(what can you do|how do you work|who are you|help|what is parhoai)\b", re.IGNORECASE
)
_APP_HELP_REPLY = (
    "I'm ParhoAI — I answer questions **only from the PDF you uploaded**, with page "
    "citations. You can also generate summaries, quizzes and revision notes from the "
    "sidebar. My answers come from your document's text; if something isn't in it, "
    "I'll say so instead of guessing."
)


class ChatTurn(BaseModel):
    """One persisted message pair for rendering."""

    role: str
    content: str
    style: str | None = None
    sources: list[dict] = []


# --------------------------------------------------------------------------- #
# Session management (FR-CHAT-1)
# --------------------------------------------------------------------------- #
def get_or_create_session(user_id: uuid.UUID, document_id: uuid.UUID) -> ChatSession:
    """Return the latest session for this user+document, creating one if needed."""
    from app.services.document_service import require_ready

    require_ready(user_id, document_id)  # ownership + readiness in one check
    with session_scope() as session:
        existing = chat_repo.latest_session_for_document(session, user_id, document_id)
        if existing is not None:
            return existing
        return chat_repo.create_session(session, user_id, document_id)


def history(user_id: uuid.UUID, session_id: uuid.UUID) -> list[ChatTurn]:
    """Full message history after verifying session ownership (SEC-6)."""
    with session_scope() as session:
        _require_session(session, user_id, session_id)
        rows = chat_repo.list_messages(session, session_id)
        return [
            ChatTurn(role=m.role, content=m.content, style=m.style, sources=m.sources or [])
            for m in rows
        ]


def clear(user_id: uuid.UUID, session_id: uuid.UUID) -> int:
    """Delete all messages of a session after ownership check (FR-CHAT-7)."""
    with session_scope() as session:
        _require_session(session, user_id, session_id)
        return chat_repo.clear_messages(session, session_id)


def _require_session(session, user_id: uuid.UUID, session_id: uuid.UUID) -> ChatSession:
    """Fetch a session or raise NotFoundError (foreign id looks like missing)."""
    row = chat_repo.get_session(session, user_id, session_id)
    if row is None:
        raise NotFoundError()
    return row


# --------------------------------------------------------------------------- #
# Ask (the heart of RAG)
# --------------------------------------------------------------------------- #
def ask(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    question: str,
    style: Style | None = None,
) -> ChatAnswer:
    """Answer one grounded question with page citations (FR-CHAT-2..8).

    Raises:
        InputTooLongError: question exceeds 2,000 chars.
        NotFoundError: session not owned by user.
        DocumentNotReadyError / AI errors: propagated safe messages.
    """
    style = style or Style()
    question = (question or "").strip()
    if not question:
        raise InputTooLongError("Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise InputTooLongError()

    # --- Local, non-AI replies (PRD §10.3) — no retrieval, no LLM ---
    if _GREETING.match(question):
        turn = _save_turn(user_id, session_id, question, _GREETING_REPLY, style, found=True)
        return ChatAnswer(text=turn.content, sources=[], found=True)
    if _APP_HELP.match(question):
        turn = _save_turn(user_id, session_id, question, _APP_HELP_REPLY, style, found=True)
        return ChatAnswer(text=turn.content, sources=[], found=True)

    # --- Ownership + document ---
    with session_scope() as session:
        chat_session = _require_session(session, user_id, session_id)
        document_id = chat_session.document_id
        recent = chat_repo.recent_messages(session, session_id, HISTORY_LIMIT)
        history_pairs = [(m.role, m.content) for m in recent]

    # --- Rate limit (app-level, §13.10) ---
    rate_limit_service.check_ai_quota(user_id)

    # --- 1. Rewrite follow-up into a standalone query (skip first message) ---
    standalone = question
    if history_pairs:
        llm = get_llm()
        rewrite_prompt = chat_prompts.build_rewrite_prompt(
            chat_prompts.format_history(history_pairs), question
        )
        with rate_limit_service.timed_usage(user_id, "chat", llm.name) as usage:
            result = llm.generate(
                system=chat_prompts.REWRITE_SYSTEM,
                prompt=rewrite_prompt,
                temperature=0.0,
                max_output_tokens=80,
            )
            usage.record_tokens(result.input_tokens, result.output_tokens)
        rewritten = result.text.strip().splitlines()[0].strip() if result.text.strip() else ""
        if rewritten and len(rewritten) <= 300:
            standalone = rewritten

    # --- 2. Retrieve ---
    embedder = get_embedder()
    with rate_limit_service.timed_usage(user_id, "embed", embedder.name):
        query_vec = embedder.embed_query(standalone)
    chunks = retrieve(document_id, query_vec)

    # --- 3. Relevance gate (FR-CHAT-4) ---
    if not chunks:
        turn = _save_turn(
            user_id, session_id, question, chat_prompts.not_found_message(style),
            style, found=False, sources=[],
        )
        return ChatAnswer(text=turn.content, sources=[], found=False)

    # --- 4. Grounded generation ---
    allowed_pages: set[int] = set()
    for c in chunks:
        allowed_pages.update(c.pages)
    context_block = chat_prompts.format_context(
        [(c.page_start, c.text) for c in chunks]
    )
    history_snippet = chat_prompts.format_history(history_pairs)
    user_prompt = chat_prompts.build_user_prompt(context_block, history_snippet, standalone)

    llm = get_llm()
    text = _generate_grounded(llm, style, user_prompt, allowed_pages, user_id)

    # --- 5. Persist (only successful answers — FR-CHAT-8) ---
    sources = [c.model_dump() for c in to_citations(chunks)]
    turn = _save_turn(user_id, session_id, question, text, style, found=True, sources=sources)
    from app.core.types import SourceCitation

    return ChatAnswer(
        text=turn.content,
        sources=[SourceCitation(**s) for s in turn.sources],
        found=True,
    )


def _generate_grounded(llm, style: Style, user_prompt: str, allowed_pages: set[int],
                       user_id: uuid.UUID) -> str:
    """Call the LLM and enforce citation validity (PRD §13.6 items 1-3)."""
    system = chat_prompts.build_system_prompt(style)
    with rate_limit_service.timed_usage(user_id, "chat", llm.name) as usage:
        result = llm.generate(system=system, prompt=user_prompt, temperature=0.2,
                              max_output_tokens=700)
        usage.record_tokens(result.input_tokens, result.output_tokens)

    text = result.text.strip()
    if not text:
        raise EmptyAIResponseError()

    # NOT_FOUND token → treat as not found (no answer from general knowledge).
    if text.replace("**", "").strip() == chat_prompts.NOT_FOUND_TOKEN:
        return chat_prompts.not_found_message(style)

    cleaned, valid, _stripped = citation_utils.validate_citations(text, allowed_pages)

    # Zero valid citations → retry ONCE with a stricter prompt (§13.6 item 3).
    if not valid:
        log.info("answer had no valid citations; retrying once")
        retry_system = chat_prompts.build_system_prompt(style, retry=True)
        with rate_limit_service.timed_usage(user_id, "chat", llm.name) as usage:
            retry = llm.generate(system=retry_system, prompt=user_prompt,
                                 temperature=0.1, max_output_tokens=700)
            usage.record_tokens(retry.input_tokens, retry.output_tokens)
        retry_text = (retry.text or "").strip()
        if retry_text and retry_text.replace("**", "") != chat_prompts.NOT_FOUND_TOKEN:
            cleaned2, valid2, _ = citation_utils.validate_citations(retry_text, allowed_pages)
            if valid2:
                return cleaned2
        # Still none: append verified sources so the student can check pages.
        return citation_utils.force_citations(cleaned, sorted(allowed_pages))

    return cleaned


def _save_turn(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    question: str,
    answer_text: str,
    style: Style,
    *,
    found: bool,
    sources: list[dict] | None = None,
) -> ChatTurn:
    """Persist the user message and the assistant answer atomically."""
    with session_scope() as session:
        _require_session(session, user_id, session_id)  # ownership re-check
        chat_repo.add_message(session, session_id, "user", question)
        row = chat_repo.add_message(
            session,
            session_id,
            "assistant",
            answer_text,
            style=style.key(),
            sources=sources,
        )
        return ChatTurn(role=row.role, content=row.content, style=row.style,
                        sources=sources or [])


def suggested_questions(user_id: uuid.UUID, document_id: uuid.UUID) -> list[str]:
    """3 LLM-suggested questions from the document's topics (PRD §11.3 D).

    Falls back to static prompts when generation fails (never blocks the UI).
    """
    static = [
        "Summarize this document",
        "What are the most important topics?",
        "Explain the main concept in simple words",
    ]
    try:
        from app.services.summary_service import get_topics

        topics = get_topics(user_id, document_id)
        if not topics:
            return static
        from app.ai.prompts import topics as topics_prompts

        llm = get_llm()
        with rate_limit_service.timed_usage(user_id, "topics", llm.name) as usage:
            result = llm.generate(
                system=topics_prompts.SUGGESTED_SYSTEM,
                prompt=topics_prompts.build_suggested_prompt([t.name for t in topics[:8]]),
                temperature=0.4,
                max_output_tokens=200,
                json_mode=True,
            )
            usage.record_tokens(result.input_tokens, result.output_tokens)
        import json

        data = json.loads(result.text)
        questions = [str(q) for q in data.get("questions", []) if q][:3]
        return questions or static
    except Exception:  # noqa: BLE001 - suggestions are best-effort
        log.info("suggested questions fell back to static list")
        return static
