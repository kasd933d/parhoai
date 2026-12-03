"""Summarizer prompts: single-shot and map-reduce (PRD §13.7, FR-SUM-1..4)."""

from __future__ import annotations

from app.ai.prompts.styles import language_name, style_instructions
from app.core.types import Style, SummaryLength, SummaryMode

PROMPT_VERSION = "summarize-1"

_MODE_INSTRUCTIONS: dict[str, str] = {
    SummaryMode.SHORT.value: (
        "Write a short summary of about 100-150 words in flowing paragraphs."
    ),
    SummaryMode.DETAILED.value: (
        "Write a detailed structured summary with these Markdown sections: "
        "## Overview, ## Section summaries (each with its page range like '(pp. 3-5)'), "
        "## Key terms, ## Takeaways."
    ),
    SummaryMode.KEY_POINTS.value: (
        "Write the key points as a Markdown bullet list (one idea per bullet, "
        "max 20 bullets). Add [p.N] citations where a point comes from specific pages."
    ),
    SummaryMode.REVISION_NOTES.value: (
        "Write revision notes as Markdown: headings, bullet points, a short "
        "'Definitions' list, and a 'Remember this' box of the most exam-relevant facts. "
        "Cite pages with [p.N]."
    ),
    SummaryMode.TOPICS.value: (
        "List the important topics of this document as Markdown. For each topic: "
        "a bullet with the topic name, a one-line description, and its page range "
        "like '(pp. 3-5)'. Order by importance. 5-12 topics."
    ),
}

_LENGTH_GUIDANCE: dict[str, str] = {
    SummaryLength.SHORT.value: "Keep it brief (shortest reasonable output).",
    SummaryLength.MEDIUM.value: "Aim for a medium length (balanced detail).",
    SummaryLength.LONG.value: "Be thorough and detailed (longest reasonable output).",
}


def build_system_prompt(mode: SummaryMode, length: SummaryLength, style: Style) -> str:
    """System prompt for summarization."""
    return (
        "You are ParhoAI, a study assistant summarising the student's own document. "
        "Use ONLY the provided text. Keep page references like [p.N] that appear in "
        "the text — never invent page numbers. Output Markdown only.\n"
        f"Task: {_MODE_INSTRUCTIONS[mode.value]}\n"
        f"{_LENGTH_GUIDANCE[length.value]}\n"
        f"Style: {style_instructions(style)}"
    )


def build_map_prompt(window_text: str) -> str:
    """Map step: mini-summary of one page window, page labels preserved."""
    return (
        "Summarise the following extract from a student's document in at most "
        "120 words. Keep the [p.N] page labels exactly as they appear. "
        "Focus on facts, definitions and conclusions.\n\n" + window_text
    )


def build_reduce_prompt(
    mini_summaries: list[str], mode: SummaryMode, length: SummaryLength, style: Style
) -> str:
    """Reduce step: merge mini-summaries into the final requested format."""
    joined = "\n\n---\n\n".join(mini_summaries)
    return (
        "Below are partial summaries of one document (with page labels). "
        "Combine them into the requested output. Keep [p.N] references; never "
        "invent pages. Do not add information that is not present.\n\n"
        f"{joined}\n\n"
        f"Task: {_MODE_INSTRUCTIONS[mode.value]}\n"
        f"{_LENGTH_GUIDANCE[length.value]}\n"
        f"Language: {language_name(style.language)}. "
        f"{'Step by step. ' if style.step_by_step else ''}"
        f"{'With labelled examples. ' if style.with_examples else ''}"
    )


def build_user_prompt(document_label: str, text: str) -> str:
    """Single-shot summarization user prompt (small documents)."""
    return f"Document: {document_label}\n\n{text}"
