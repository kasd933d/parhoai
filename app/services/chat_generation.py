"""Answer generation: local non-AI replies, streaming and citation validation.

Covers PRD §10.3 (static greetings/app-help) and §13.4–13.6 (grounded LLM
answers). Split from :mod:`app.services.chat_service` for the NFR-7
module-size guideline. The LLM instance is passed in as a parameter, so the
provider-factory call (``get_llm``) stays in ``chat_service`` — that module is
the monkeypatch seam the test suite uses.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.ai.base import StreamingLLMProvider
from app.ai.prompts import chat as chat_prompts
from app.ai.rag import citations as citation_utils
from app.ai.rag.retriever import RetrievedChunk, to_citations
from app.core.errors import EmptyAIResponseError
from app.core.logging import get_logger
from app.core.types import Style
from app.services import rate_limit_service
from app.services.chat_session import _save_turn

log = get_logger(__name__)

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


def _local_reply(question: str) -> str | None:
    """Static, non-AI replies for greetings/app-help (PRD §10.3), else None."""
    if _GREETING.match(question):
        return _GREETING_REPLY
    if _APP_HELP.match(question):
        return _APP_HELP_REPLY
    return None


@dataclass
class _Prep:
    """Post-retrieval state needed to generate one answer (§13.4 steps 4–6)."""

    found: bool
    chunks: list[RetrievedChunk] = field(default_factory=list)
    allowed_pages: set[int] = field(default_factory=set)
    user_prompt: str = ""


def _stream_grounded(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    question: str,
    style: Style,
    prep: _Prep,
    llm: StreamingLLMProvider,
) -> Iterator[str]:
    """Yield answer deltas, then validate citations and persist (§13.6).

    The usage row is written when the stream finishes (or fails); the
    assistant message is saved only after a complete, citation-valid answer.
    """
    parts: list[str] = []
    with rate_limit_service.timed_usage(user_id, "chat", llm.name):
        for delta in llm.stream(
            system=chat_prompts.build_system_prompt(style),
            prompt=prep.user_prompt,
            temperature=0.2,
            max_output_tokens=700,
        ):
            parts.append(delta)
            yield delta
        text = "".join(parts).strip()
        if not text:
            raise EmptyAIResponseError()

    # NOT_FOUND token → not found (no answer from general knowledge, FR-CHAT-4).
    if text.replace("**", "").strip() == chat_prompts.NOT_FOUND_TOKEN:
        _save_turn(
            user_id,
            session_id,
            question,
            chat_prompts.not_found_message(style),
            style,
            found=False,
            sources=[],
        )
        return

    cleaned, valid, _stripped = citation_utils.validate_citations(text, prep.allowed_pages)
    if not valid:
        # §13.6 item 3: retry ONCE (non-streaming — the page re-renders from
        # history after the run, so the retry text replaces the streamed text).
        log.info("streamed answer had no valid citations; retrying once")
        cleaned = _generate_grounded(llm, style, prep.user_prompt, prep.allowed_pages, user_id)
        if cleaned == chat_prompts.not_found_message(style):
            # The retry itself declined to answer from the document.
            _save_turn(user_id, session_id, question, cleaned, style, found=False, sources=[])
            return

    sources = [c.model_dump() for c in to_citations(prep.chunks)]
    _save_turn(user_id, session_id, question, cleaned, style, found=True, sources=sources)


def _generate_grounded(
    llm, style: Style, user_prompt: str, allowed_pages: set[int], user_id: uuid.UUID
) -> str:
    """Call the LLM and enforce citation validity (PRD §13.6 items 1-3)."""
    system = chat_prompts.build_system_prompt(style)
    with rate_limit_service.timed_usage(user_id, "chat", llm.name) as usage:
        result = llm.generate(
            system=system, prompt=user_prompt, temperature=0.2, max_output_tokens=700
        )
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
            retry = llm.generate(
                system=retry_system, prompt=user_prompt, temperature=0.1, max_output_tokens=700
            )
            usage.record_tokens(retry.input_tokens, retry.output_tokens)
        retry_text = (retry.text or "").strip()
        if retry_text and retry_text.replace("**", "") != chat_prompts.NOT_FOUND_TOKEN:
            cleaned2, valid2, _ = citation_utils.validate_citations(retry_text, allowed_pages)
            if valid2:
                return cleaned2
        # Still none: append verified sources so the student can check pages.
        return citation_utils.force_citations(cleaned, sorted(allowed_pages))

    return cleaned
