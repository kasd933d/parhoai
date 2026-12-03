"""Style instruction clauses for prompts (PRD §10.6, §13.5 style map).

Styles compose: language + optional step-by-step + optional examples.
"""

from __future__ import annotations

from app.core.types import Style

PROMPT_VERSION = "styles-1"

_LANGUAGE_CLAUSES: dict[str, str] = {
    "english": "Answer in clear, natural English.",
    "simple_english": (
        "Answer in Simple English: short sentences, grade-8 vocabulary at most, "
        "define any technical term the first time you use it. An analogy is "
        "allowed but must be labelled 'Analogy'."
    ),
    "roman_urdu": (
        "Answer in Roman Urdu (Urdu written in English letters), friendly "
        "conversational tone. Keep technical terms in English and explain them "
        "in Roman Urdu right after. Do NOT use Urdu script."
    ),
}

_STEP_BY_STEP = "Explain step by step: use numbered steps, one idea per step."

_WITH_EXAMPLES = (
    "Add 1-2 examples to make the idea concrete. Label each one exactly "
    "'Example (illustrative)'. Facts must still come from the document."
)


def style_instructions(style: Style) -> str:
    """Compose the ``{style_instructions}`` block for grounded prompts."""
    parts = [_LANGUAGE_CLAUSES.get(style.language, _LANGUAGE_CLAUSES["english"])]
    if style.step_by_step:
        parts.append(_STEP_BY_STEP)
    if style.with_examples:
        parts.append(_WITH_EXAMPLES)
    return " ".join(parts)


def language_name(language: str) -> str:
    """Human-readable language name for UI/prompt labels."""
    return {
        "english": "English",
        "simple_english": "Simple English",
        "roman_urdu": "Roman Urdu",
    }.get(language, language)
