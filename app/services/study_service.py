"""Study Mode service: overview, mastery, next topic, revision Q&A (PRD §8.7).

Progress formulas (§10.7):
- Topic mastery = weighted accuracy over the last 3 attempts' answers tagged
  with that topic (weights easy=1, medium=1.5, hard=2); needs ≥3 answers.
- Status: Not started / Needs work (<60%) / Getting there (60–84%) / Strong (≥85%)
- Readiness % = average mastery across ALL topics (not-started = 0)
- Suggested next = weakest attempted topic, else first not-started topic
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from app.ai.factory import get_llm
from app.ai.prompts import topics as topics_prompts
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.core.types import Style
from app.db.engine import session_scope
from app.db.models import Topic
from app.db.repositories import chunks as chunks_repo
from app.db.repositories import progress as progress_repo
from app.db.repositories import quiz as quiz_repo
from app.services import rate_limit_service
from app.services.document_service import require_ready
from app.services.summary_service import get_topics

log = get_logger(__name__)

#: Status thresholds (§10.7).
STRONG = 0.85
GETTING_THERE = 0.60
REVISION_QUESTION_COUNT = 5


@dataclass
class TopicProgress:
    """Mastery display data for one topic."""

    topic: Topic
    mastery: float  # 0..1 (0 when no data)
    answered: int
    status: str  # Not started | Needs work | Getting there | Strong

    @property
    def pages_label(self) -> str:
        if self.topic.page_start and self.topic.page_end:
            if self.topic.page_start == self.topic.page_end:
                return f"p. {self.topic.page_start}"
            return f"pp. {self.topic.page_start}–{self.topic.page_end}"
        return ""


@dataclass
class StudyOverview:
    """Everything the Study Mode page needs (FR-STUDY-1..5)."""

    readiness: float  # 0..100
    topics: list[TopicProgress] = field(default_factory=list)
    next_topic: TopicProgress | None = None


def status_for(mastery: float, answered: int) -> str:
    """Map mastery to the PRD status label (§10.7)."""
    if answered == 0:
        return "Not started"
    if mastery < GETTING_THERE:
        return "Needs work"
    if mastery < STRONG:
        return "Getting there"
    return "Strong"


def overview(user_id: uuid.UUID, document_id: uuid.UUID) -> StudyOverview:
    """Compute readiness, per-topic progress and the suggested next topic."""
    require_ready(user_id, document_id)
    topics = get_topics(user_id, document_id)
    with session_scope() as session:
        progress = progress_repo.for_document(
            user_id=user_id, session=session, topic_ids=[t.id for t in topics]
        )

    items: list[TopicProgress] = []
    for topic in topics:
        row = progress.get(topic.id)
        mastery = float(row.mastery) if row is not None else 0.0
        answered = int(row.answered) if row is not None else 0
        items.append(
            TopicProgress(
                topic=topic,
                mastery=mastery,
                answered=answered,
                status=status_for(mastery, answered),
            )
        )

    # Readiness = average mastery over ALL topics (not-started counts 0).
    readiness = (sum(i.mastery for i in items) / len(items) * 100) if items else 0.0

    # Suggested next: weakest attempted, else first not-started (§10.7).
    attempted = [i for i in items if i.answered > 0]
    not_started = [i for i in items if i.answered == 0]
    # Order not-started by importance (repo already sorts by importance desc).
    next_topic = (
        min(attempted, key=lambda i: i.mastery)
        if attempted
        else (not_started[0] if not_started else None)
    )

    return StudyOverview(readiness=readiness, topics=items, next_topic=next_topic)


@dataclass
class QAPair:
    """One revision question with its answer and page references."""

    question: str
    answer: str
    pages: list[int]


def get_topic(topic_id: uuid.UUID) -> Topic | None:
    """Fetch a topic by id (Study Mode explain/revision panel). None if unknown."""
    with session_scope() as session:
        return quiz_repo.get_topic(session, topic_id)


def revision_questions(
    user_id: uuid.UUID, document_id: uuid.UUID, topic: Topic, style: Style | None = None
) -> list[QAPair]:
    """Generate 5 likely exam questions for a topic, grounded (FR-STUDY-2)."""
    style = style or Style(language="english")
    require_ready(user_id, document_id)

    # Verify topic belongs to the document (ownership).
    with session_scope() as session:
        stored = quiz_repo.get_topic(session, topic.id)
        if stored is None or stored.document_id != document_id:
            raise NotFoundError()
        rows = chunks_repo.get_all_for_document(session, document_id)

    # Context: chunks whose pages overlap the topic's page range.
    relevant = [
        r
        for r in rows
        if stored.page_start is None
        or (
            r.page_start <= (stored.page_end or r.page_end)
            and r.page_end >= (stored.page_start or r.page_start)
        )
    ]
    if not relevant:
        relevant = rows[:8]
    context_block = "\n".join(f"[p.{r.page_start}] {r.text}" for r in relevant[:10])

    rate_limit_service.check_ai_quota(user_id)
    llm = get_llm()
    with rate_limit_service.timed_usage(user_id, "revision", llm.name) as usage:
        result = llm.generate(
            system=topics_prompts.REVISION_SYSTEM,
            prompt=topics_prompts.build_revision_prompt(context_block, stored.name),
            temperature=0.4,
            max_output_tokens=1200,
            json_mode=True,
        )
        usage.record_tokens(result.input_tokens, result.output_tokens)

    return _parse_revision_json(result.text, REVISION_QUESTION_COUNT)


def _parse_revision_json(raw: str, n: int) -> list[QAPair]:
    """Validate revision Q&A JSON (schema from PRD §13.5 JSON prompts)."""
    import json

    from pydantic import BaseModel, Field

    class QAIn(BaseModel):
        question: str = Field(min_length=1)
        answer: str = Field(min_length=1)
        pages: list[int] = Field(default_factory=list)

    class QAPayload(BaseModel):
        questions: list[QAIn]

    try:
        payload = QAPayload.model_validate(json.loads(raw))
    except Exception as exc:  # noqa: BLE001
        log.warning("revision JSON invalid: %s", type(exc).__name__)
        return []

    seen: set[str] = set()
    out: list[QAPair] = []
    for item in payload.questions:
        key = " ".join(item.question.lower().split())
        if key in seen:
            continue
        seen.add(key)
        out.append(
            QAPair(question=item.question, answer=item.answer, pages=sorted(set(item.pages)))
        )
        if len(out) >= n:
            break
    return out
