"""Summarizer service with caching and map-reduce for large docs (PRD §8.4, §13.7).

- ≤ ~24k chars → single LLM call with [p.N]-labelled pages
- Larger → group pages into ~12k-char windows → map mini-summaries → reduce
- Results cached by (document, mode, length, language); Regenerate bypasses cache
"""

from __future__ import annotations

import uuid

from app.ai.factory import get_llm
from app.ai.prompts import summarize as sum_prompts
from app.ai.prompts.chat import NOT_FOUND_TOKEN
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.core.types import Style, SummaryLength, SummaryMode
from app.db.engine import session_scope
from app.db.models import Summary, Topic
from app.db.repositories import chunks as chunks_repo
from app.db.repositories import documents as docs_repo
from app.db.repositories import quiz as quiz_repo
from app.services import rate_limit_service
from app.services.document_service import require_ready

log = get_logger(__name__)

#: Single-shot threshold: ~24k chars ≈ 6k tokens (PRD §13.7).
SINGLE_SHOT_MAX_CHARS = 24_000
#: Map window size in characters (~12k chars ≈ 3k tokens).
WINDOW_CHARS = 12_000
#: Cap on map calls; beyond this, windows grow (PRD §13.7).
MAX_MAP_CALLS = 12


class SummaryResult:
    """Cached or freshly generated summary."""

    def __init__(self, content: str, from_cache: bool) -> None:
        self.content = content
        self.from_cache = from_cache


def _document_pages(user_id: uuid.UUID, document_id: uuid.UUID) -> list[tuple[int, str]]:
    """Load (page, text) pairs from stored chunks, ordered by page."""
    with session_scope() as session:
        if docs_repo.get_by_id(session, user_id, document_id) is None:
            raise NotFoundError()
        rows = chunks_repo.get_all_for_document(session, document_id)
    pages: dict[int, list[str]] = {}
    for row in rows:
        for page in range(row.page_start, row.page_end + 1):
            pages.setdefault(page, []).append(row.text)
    return [(page, "\n\n".join(parts)) for page, parts in sorted(pages.items())]


def _page_labelled_text(pages: list[tuple[int, str]], max_chars: int | None = None) -> str:
    """Join pages with their [p.N] labels, optionally truncated."""
    parts = []
    total = 0
    for page, text in pages:
        block = f"[p.{page}] {text}"
        if max_chars and total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    return "\n\n".join(parts)


def _windows(pages: list[tuple[int, str]], window_chars: int) -> list[str]:
    """Group consecutive pages into ~window_chars labelled windows (§13.7)."""
    windows: list[str] = []
    current: list[str] = []
    size = 0
    for page, text in pages:
        block = f"[p.{page}] {text}"
        if size + len(block) > window_chars and current:
            windows.append("\n\n".join(current))
            current, size = [], 0
        current.append(block)
        size += len(block)
    if current:
        windows.append("\n\n".join(current))
    # Enforce the map-call cap by merging the excess into larger windows.
    if len(windows) > MAX_MAP_CALLS:
        merged: list[str] = []
        per_group = -(-len(windows) // MAX_MAP_CALLS)
        for i in range(0, len(windows), per_group):
            merged.append("\n\n".join(windows[i : i + per_group]))
        windows = merged
    return windows


def summarize(
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    mode: SummaryMode,
    length: SummaryLength = SummaryLength.MEDIUM,
    style: Style | None = None,
    force: bool = False,
) -> SummaryResult:
    """Generate (or fetch cached) summary for a document (FR-SUM-1..5)."""
    style = style or Style(language="english")
    require_ready(user_id, document_id)

    with session_scope() as session:
        if not force:
            cached = quiz_repo.get_summary(
                session, document_id, mode.value, length.value, style.language
            )
            if cached is not None:
                return SummaryResult(cached.content, from_cache=True)

    rate_limit_service.check_ai_quota(user_id)
    pages = _document_pages(user_id, document_id)
    if not pages:
        raise NotFoundError("Document has no indexed text.")

    llm = get_llm()
    total_chars = sum(len(t) for _, t in pages)

    with rate_limit_service.timed_usage(user_id, "summary", llm.name):
        if total_chars <= SINGLE_SHOT_MAX_CHARS:
            content = _single_shot(llm, pages, mode, length, style)
        else:
            content = _map_reduce(llm, pages, mode, length, style)

    # Persist cache (replace any stale entry from a Regenerate).
    with session_scope() as session:
        quiz_repo.delete_summary(session, document_id, mode.value, length.value, style.language)
        quiz_repo.save_summary(
            session,
            Summary(
                document_id=document_id,
                mode=mode.value,
                length=length.value,
                language=style.language,
                content=content,
                prompt_version=sum_prompts.PROMPT_VERSION,
            ),
        )
    return SummaryResult(content, from_cache=False)


def _single_shot(llm, pages, mode: SummaryMode, length: SummaryLength, style: Style) -> str:
    """One call for small documents (all pages labelled)."""
    system = sum_prompts.build_system_prompt(mode, length, style)
    prompt = sum_prompts.build_user_prompt(
        "uploaded document", _page_labelled_text(pages, max_chars=SINGLE_SHOT_MAX_CHARS)
    )
    result = llm.generate(system=system, prompt=prompt, temperature=0.2, max_output_tokens=1200)
    return _clean(result.text)


def _map_reduce(llm, pages, mode: SummaryMode, length: SummaryLength, style: Style) -> str:
    """Map windows to mini-summaries, then reduce into the requested format."""
    windows = _windows(pages, WINDOW_CHARS)
    system_map = (
        "Summarise the extract below in at most 120 words. Keep [p.N] labels "
        "exactly. Focus on facts, definitions and conclusions. Output plain text."
    )
    mini: list[str] = []
    for window in windows:
        result = llm.generate(
            system=system_map,
            prompt=sum_prompts.build_map_prompt(window),
            temperature=0.2,
            max_output_tokens=400,
        )
        mini.append(_clean(result.text))

    system_reduce = sum_prompts.build_system_prompt(mode, length, style)
    reduce_prompt = sum_prompts.build_reduce_prompt(mini, mode, length, style)
    result = llm.generate(
        system=system_reduce, prompt=reduce_prompt, temperature=0.2, max_output_tokens=1600
    )
    return _clean(result.text)


def _clean(text: str) -> str:
    """Strip whitespace and any accidental NOT_FOUND token."""
    text = (text or "").strip()
    if text.replace("**", "") == NOT_FOUND_TOKEN:
        return ""
    return text


# --------------------------------------------------------------------------- #
# Topics (FR-STUDY-1) — cached per document
# --------------------------------------------------------------------------- #
def get_topics(user_id: uuid.UUID, document_id: uuid.UUID, force: bool = False) -> list[Topic]:
    """Important topics for a document; generated once and cached (§8.7)."""
    require_ready(user_id, document_id)
    with session_scope() as session:
        existing = quiz_repo.list_topics(session, document_id)
        if existing and not force:
            return list(existing)

    rate_limit_service.check_ai_quota(user_id)
    pages = _document_pages(user_id, document_id)
    context_block = _page_labelled_text(pages, max_chars=15_000)

    from app.ai.prompts import topics as topics_prompts

    llm = get_llm()
    with rate_limit_service.timed_usage(user_id, "topics", llm.name) as usage:
        result = llm.generate(
            system=topics_prompts.TOPICS_SYSTEM,
            prompt=topics_prompts.build_topics_prompt(context_block),
            temperature=0.3,
            max_output_tokens=1500,
            json_mode=True,
        )
        usage.record_tokens(result.input_tokens, result.output_tokens)

    parsed = _parse_topics_json(result.text, document_id, pages)

    with session_scope() as session:
        quiz_repo.replace_topics(session, document_id, parsed)
        return list(parsed)


def _parse_topics_json(
    raw: str, document_id: uuid.UUID, pages: list[tuple[int, str]]
) -> list[Topic]:
    """Validate LLM topic JSON with Pydantic-like manual checks (PRD §13.5)."""
    import json

    from pydantic import BaseModel, Field, field_validator

    class TopicIn(BaseModel):
        name: str = Field(min_length=1, max_length=150)
        description: str = ""
        page_start: int | None = None
        page_end: int | None = None
        importance: int = Field(default=3, ge=1, le=5)

        @field_validator("name")
        @classmethod
        def _strip(cls, v: str) -> str:
            return v.strip()

    class TopicList(BaseModel):
        topics: list[TopicIn]

    valid_pages = {p for p, _ in pages}
    try:
        data = json.loads(raw)
        parsed = TopicList.model_validate(data)
    except Exception as exc:  # noqa: BLE001 - invalid JSON from LLM
        log.warning("topic JSON invalid: %s", type(exc).__name__)
        return []

    seen: set[str] = set()
    topics: list[Topic] = []
    for item in parsed.topics[:12]:  # max 12 topics (§10.7)
        key = item.name.lower()
        if key in seen:
            continue
        seen.add(key)
        # Clamp page ranges to pages that actually exist.
        start = item.page_start if item.page_start in valid_pages else min(valid_pages, default=1)
        end = item.page_end if item.page_end in valid_pages else start
        if end < start:
            start, end = end, start
        topics.append(
            Topic(
                document_id=document_id,
                name=item.name,
                description=item.description[:400],
                page_start=start,
                page_end=end,
                importance=item.importance,
            )
        )
    return topics
