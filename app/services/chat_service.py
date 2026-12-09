"""Grounded chat service — the RAG orchestration core (PRD §8.3, §13.4–13.6).

Per question:
1. Load last N=6 messages (ownership checked)
2. Rewrite follow-ups into a standalone query (skipped on first message)
3. Embed query → retrieve top-k → relevance gate
4. Below gate → not-found template (no LLM answer call, FR-CHAT-4)
5. Else → grounded prompt → LLM → validate citations ⊆ retrieved pages
6. Persist user + assistant messages + sources (failed calls are never saved)

M10 (FR-CHAT-9): :func:`ask_stream` runs steps 1–4 eagerly (so setup errors
surface before any answer bubble exists) and then streams step 5 as text
deltas — persistence still happens only for complete, valid answers.

NFR-7 split: session persistence lives in :mod:`app.services.chat_session`
and answer generation in :mod:`app.services.chat_generation`. This module keeps
the orchestration entry points plus the provider-factory calls
(``get_llm``/``get_embedder``/``retrieve``) that the test suite monkeypatches.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator

from app.ai.base import StreamingLLMProvider
from app.ai.factory import get_embedder, get_llm
from app.ai.prompts import chat as chat_prompts
from app.ai.rag.retriever import retrieve, to_citations
from app.core.errors import InputTooLongError
from app.core.logging import get_logger
from app.core.types import ChatAnswer, Style
from app.db.engine import session_scope
from app.db.repositories import chat as chat_repo
from app.services import rate_limit_service
from app.services.chat_generation import (
    _generate_grounded,
    _local_reply,
    _Prep,
    _stream_grounded,
)
from app.services.chat_session import (
    ChatTurn,
    _require_session,
    _save_turn,
    clear,
    get_or_create_session,
    history,
)

log = get_logger(__name__)

__all__ = [
    "HISTORY_LIMIT",
    "MAX_QUESTION_CHARS",
    "ChatTurn",
    "ask",
    "ask_stream",
    "clear",
    "get_or_create_session",
    "history",
    "suggested_questions",
]

#: Max question length (SEC-7).
MAX_QUESTION_CHARS = 2000
#: Conversation context window (FR-CHAT-5).
HISTORY_LIMIT = 6


# --------------------------------------------------------------------------- #
# Ask (the heart of RAG)
# --------------------------------------------------------------------------- #
def _validate_question(question: str) -> str:
    """Strip and bounds-check the question (SEC-7)."""
    question = (question or "").strip()
    if not question:
        raise InputTooLongError("Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise InputTooLongError()
    return question


def _prepare(user_id: uuid.UUID, session_id: uuid.UUID, question: str) -> _Prep:
    """Ownership + quota + rewrite + retrieve + relevance gate (FR-CHAT-2/4).

    Runs eagerly for streaming so setup failures raise before any answer
    bubble is opened (FR-CHAT-8 / §18.5 QA).
    """
    with session_scope() as session:
        _require_session(session, user_id, session_id)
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
    with session_scope() as session:
        chat_session = _require_session(session, user_id, session_id)
        document_id = chat_session.document_id
    embedder = get_embedder()
    with rate_limit_service.timed_usage(user_id, "embed", embedder.name):
        query_vec = embedder.embed_query(standalone)
    chunks = retrieve(document_id, query_vec, query_text=standalone)

    if not chunks:
        return _Prep(found=False)

    # --- 3. Grounded prompt (FR-CHAT-2) ---
    allowed_pages: set[int] = set()
    for c in chunks:
        allowed_pages.update(c.pages)
    context_block = chat_prompts.format_context([(c.page_start, c.text) for c in chunks])
    history_snippet = chat_prompts.format_history(history_pairs)
    user_prompt = chat_prompts.build_user_prompt(context_block, history_snippet, standalone)
    return _Prep(found=True, chunks=chunks, allowed_pages=allowed_pages, user_prompt=user_prompt)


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
    question = _validate_question(question)

    # --- Local, non-AI replies (PRD §10.3) — no retrieval, no LLM ---
    local = _local_reply(question)
    if local is not None:
        turn = _save_turn(user_id, session_id, question, local, style, found=True)
        return ChatAnswer(text=turn.content, sources=[], found=True)

    prep = _prepare(user_id, session_id, question)

    # --- Relevance gate (FR-CHAT-4) ---
    if not prep.found:
        turn = _save_turn(
            user_id,
            session_id,
            question,
            chat_prompts.not_found_message(style),
            style,
            found=False,
            sources=[],
        )
        return ChatAnswer(text=turn.content, sources=[], found=False)

    # --- Grounded generation ---
    llm = get_llm()
    text = _generate_grounded(llm, style, prep.user_prompt, prep.allowed_pages, user_id)

    # LLM declined via the NOT_FOUND token (FR-CHAT-4 defence-in-depth: retrieval
    # passed the gate but the context had no answer) — the template came back,
    # so mark the turn not-found exactly like the retrieval gate does.
    if text == chat_prompts.not_found_message(style):
        turn = _save_turn(user_id, session_id, question, text, style, found=False, sources=[])
        return ChatAnswer(text=turn.content, sources=[], found=False)

    # --- Persist (only successful answers — FR-CHAT-8) ---
    sources = [c.model_dump() for c in to_citations(prep.chunks)]
    turn = _save_turn(user_id, session_id, question, text, style, found=True, sources=sources)
    from app.core.types import SourceCitation

    return ChatAnswer(
        text=turn.content,
        sources=[SourceCitation(**s) for s in turn.sources],
        found=True,
    )


def ask_stream(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    question: str,
    style: Style | None = None,
) -> Iterator[str]:
    """Stream the grounded answer as text deltas (FR-CHAT-8/9, milestone M10).

    Validation, ownership, quota, rewrite and retrieval run **eagerly** —
    they raise before this function returns, so the UI can show §17 errors
    without opening an assistant bubble. Local replies and the not-found
    template come back as a single-delta iterator. The exchange is persisted
    only once fully generated (a failed or partially-consumed stream is
    never saved — FR-CHAT-8).
    """
    style = style or Style()
    question = _validate_question(question)

    # --- Local, non-AI replies (PRD §10.3) — no retrieval, no LLM ---
    local = _local_reply(question)
    if local is not None:
        turn = _save_turn(user_id, session_id, question, local, style, found=True)
        return iter([turn.content])

    prep = _prepare(user_id, session_id, question)

    # --- Relevance gate (FR-CHAT-4): single-delta not-found template ---
    if not prep.found:
        turn = _save_turn(
            user_id,
            session_id,
            question,
            chat_prompts.not_found_message(style),
            style,
            found=False,
            sources=[],
        )
        return iter([turn.content])

    llm = get_llm()
    if not isinstance(llm, StreamingLLMProvider):
        # Provider (or test fake) cannot stream: single-delta fallback.
        text = _generate_grounded(llm, style, prep.user_prompt, prep.allowed_pages, user_id)
        sources = [c.model_dump() for c in to_citations(prep.chunks)]
        turn = _save_turn(user_id, session_id, question, text, style, found=True, sources=sources)
        return iter([turn.content])
    return _stream_grounded(user_id, session_id, question, style, prep, llm)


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
