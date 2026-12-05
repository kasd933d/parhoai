"""Simple Explanation mode (PRD §8.6, FR-EXP-1..4).

Document-grounded by default: retrieval first, then a style-specific prompt.
Illustrative examples must be labelled; facts come from the document.
"""

from __future__ import annotations

import uuid

from app.ai.factory import get_embedder, get_llm
from app.ai.prompts import topics as topics_prompts
from app.ai.prompts.chat import NOT_FOUND_TOKEN, not_found_message
from app.ai.prompts.styles import style_instructions
from app.ai.rag.retriever import retrieve, to_citations
from app.core.errors import InputTooLongError
from app.core.logging import get_logger
from app.core.types import SourceCitation, Style
from app.services import rate_limit_service
from app.services.document_service import require_ready

log = get_logger(__name__)

MAX_CONCEPT_CHARS = 2000


class Explanation:
    """Result of one explanation request."""

    def __init__(self, text: str, sources: list[SourceCitation], found: bool = True) -> None:
        self.text = text
        self.sources = sources
        self.found = found


def explain(
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    concept: str,
    style: Style | None = None,
) -> Explanation:
    """Explain a concept in the requested style, grounded in the document.

    Raises:
        InputTooLongError: concept text too long.
        NotFoundError: foreign document.
    """
    style = style or Style(language="simple_english")
    concept = (concept or "").strip()
    if not concept:
        raise InputTooLongError("Please enter a concept to explain.")
    if len(concept) > MAX_CONCEPT_CHARS:
        raise InputTooLongError()

    require_ready(user_id, document_id)

    # --- Retrieval (FR-EXP-3: grounded by default) ---
    embedder = get_embedder()
    with rate_limit_service.timed_usage(user_id, "embed", embedder.name):
        query_vec = embedder.embed_query(concept)
    chunks = retrieve(document_id, query_vec, query_text=concept)

    if not chunks:
        return Explanation(not_found_message(style), [], found=False)

    allowed_pages: set[int] = set()
    for c in chunks:
        allowed_pages.update(c.pages)
    context_block = "\n".join(f"[p.{c.page_start}] {c.text}" for c in chunks)

    system = topics_prompts.EXPLAIN_SYSTEM.format(style_instructions=style_instructions(style))
    prompt = topics_prompts.build_explain_prompt(context_block, concept)

    llm = get_llm()
    with rate_limit_service.timed_usage(user_id, "explain", llm.name) as usage:
        result = llm.generate(system=system, prompt=prompt, temperature=0.2, max_output_tokens=700)
        usage.record_tokens(result.input_tokens, result.output_tokens)

    text = (result.text or "").strip()
    if not text:
        from app.core.errors import EmptyAIResponseError

        raise EmptyAIResponseError()
    if text.replace("**", "") == NOT_FOUND_TOKEN:
        return Explanation(not_found_message(style), [], found=False)

    # Validate citations (PRD §13.6 item 3).
    from app.ai.rag import citations as citation_utils

    cleaned, valid, _ = citation_utils.validate_citations(text, allowed_pages)
    if not valid:
        cleaned = citation_utils.force_citations(cleaned, sorted(allowed_pages)[:5])

    return Explanation(cleaned, to_citations(chunks), found=True)


def quick_styles(concept: str) -> dict[str, Style]:
    """Pre-built styles for the chat inline buttons (FR-EXP-1)."""
    return {
        "simpler": Style(language="simple_english"),
        "roman_urdu": Style(language="roman_urdu"),
        "step_by_step": Style(language="english", step_by_step=True),
        "example": Style(language="english", with_examples=True),
    }
