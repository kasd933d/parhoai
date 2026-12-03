"""Quiz generation prompt with a strict JSON contract (PRD §10.5, §13.8)."""

from __future__ import annotations

from app.ai.prompts.styles import language_name
from app.core.types import Difficulty

PROMPT_VERSION = "quiz-1"

JSON_INSTRUCTION = (
    "Return ONLY valid JSON matching the schema. No markdown fences, no commentary."
)

SCHEMA_DOC = """{
  "questions": [
    {
      "question": "string",
      "options": ["string", "string", "string", "string"],
      "correct_index": 0,
      "explanation": "string (1-3 sentences, grounded in the document)",
      "pages": [3],
      "topic": "string",
      "difficulty": "easy|medium|hard"
    }
  ]
}"""

DIFFICULTY_GUIDE = (
    "Difficulty definitions: easy = direct recall of a stated fact; "
    "medium = understanding/application of a stated idea; "
    "hard = multi-step reasoning or distinguishing close concepts using document content."
)

ONE_EXAMPLE = """Example of the expected output:
{"questions":[{"question":"What does photosynthesis produce?","options":["Glucose","Oxygen only","Water","Nitrogen"],"correct_index":0,"explanation":"The document states photosynthesis converts CO2 and water into glucose (p. 12).","pages":[12],"topic":"Photosynthesis","difficulty":"easy"}]}"""


def build_system_prompt(n: int, difficulty: Difficulty, language: str) -> str:
    """System prompt requesting exactly the quiz JSON contract."""
    diff_line = (
        "Mix easy, medium and hard questions."
        if difficulty == Difficulty.MIXED
        else f"Every question must be '{difficulty.value}' difficulty."
    )
    return (
        "You are ParhoAI, a strict exam-question writer. Generate multiple-choice "
        "questions that can be answered ONLY from the provided document excerpts. "
        "Every question needs exactly 4 distinct options, exactly one correct "
        "answer, an explanation citing the document, page numbers from the "
        "excerpts, and a topic tag.\n"
        f"{DIFFICULTY_GUIDE}\n{diff_line}\n"
        f"Write the question text in {language_name(language)}.\n"
        f"Produce exactly {n} questions.\n"
        f"{JSON_INSTRUCTION}\nSchema:\n{SCHEMA_DOC}\n{ONE_EXAMPLE}"
    )


def build_user_prompt(context_block: str, topic_focus: str | None = None) -> str:
    """User prompt carrying the sampled document chunks."""
    focus = f"Focus especially on the topic: {topic_focus}.\n" if topic_focus else ""
    return f"{focus}Document excerpts:\n<context>\n{context_block}\n</context>"


def build_repair_prompt(raw_output: str) -> str:
    """Second-chance prompt when the first JSON failed validation (FR-QUIZ-3)."""
    return (
        "Your previous output was not valid JSON for this schema. "
        "Fix it and return ONLY valid JSON.\n"
        f"Schema:\n{SCHEMA_DOC}\n\nPrevious output:\n{raw_output[:4000]}"
    )
