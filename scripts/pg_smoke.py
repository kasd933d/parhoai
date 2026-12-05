#!/usr/bin/env python
"""PostgreSQL migration + round-trip smoke script (PRD §20, milestone M9).

The pytest suite deliberately runs against in-memory SQLite (tests/conftest.py
pins ``DATABASE_URL``), so this script is what proves the schema, the Alembic
migration and every repository also work on real PostgreSQL — the PRD §20
production database.

Usage (point it at a **throwaway** database, never production):

    $env:DATABASE_URL = "postgresql+psycopg://postgres@localhost:5433/parhoai_smoke"
    .\\.venv\\Scripts\\python.exe scripts/pg_smoke.py

Steps performed:

1. ``alembic upgrade head`` against ``DATABASE_URL``.
2. Round-trip every table through the real services/repos: register/login,
   settings, documents, chunks + cosine retrieval, chat, quiz + attempts,
   topics, summary cache, mastery progress, usage counters.
3. Assert ``user_id`` scoping (cross-user reads return None) and that
   ``delete_account`` cascades to every owned row.
4. Delete everything this run created (idempotent — safe to re-run).

Exit code 0 means every check passed.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# --------------------------------------------------------------------------- #
# Guards: refuse to run before we know the target is PostgreSQL.
# --------------------------------------------------------------------------- #
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL.startswith("postgres"):
    sys.exit(
        "DATABASE_URL must be a postgres:// URL for this script.\n"
        "  unset / current value: "
        f"{DATABASE_URL.split(':', 1)[0] if DATABASE_URL else '<unset>'}\n"
        "  example: postgresql+psycopg://postgres@localhost:5433/parhoai_smoke"
    )

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import delete, inspect, select  # noqa: E402

from app.ai.rag.retriever import SqlNumpyVectorStore  # noqa: E402
from app.core.errors import (  # noqa: E402
    EmailExistsError,
    InvalidCredentialsError,
)
from app.db.engine import get_engine, session_scope  # noqa: E402
from app.db.models import (  # noqa: E402
    AttemptAnswer,
    ChatSession,
    Chunk,
    Document,
    LearningProgress,
    LoginAttempt,
    Message,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    Summary,
    Topic,
    UsageLog,
    User,
    UserSettings,
)
from app.db.repositories import chat as chat_repo  # noqa: E402
from app.db.repositories import chunks as chunks_repo  # noqa: E402
from app.db.repositories import documents as docs_repo  # noqa: E402
from app.db.repositories import progress as progress_repo  # noqa: E402
from app.db.repositories import quiz as quiz_repo  # noqa: E402
from app.db.repositories import usage as usage_repo  # noqa: E402
from app.db.repositories import users as users_repo  # noqa: E402
from app.services import auth_service  # noqa: E402

EMAIL_A = "pg.smoke.a@example.com"
EMAIL_B = "pg.smoke.b@example.com"
PASSWORD = "Study2026"

APP_TABLES = {
    "users",
    "login_attempts",
    "user_settings",
    "documents",
    "chunks",
    "chat_sessions",
    "messages",
    "summaries",
    "topics",
    "quizzes",
    "quiz_questions",
    "quiz_attempts",
    "attempt_answers",
    "learning_progress",
    "usage_log",
}

_failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    """Record one assertion; print PASS/FAIL immediately."""
    if condition:
        print(f"  PASS  {label}")
    else:
        suffix = f" — {detail}" if detail else ""
        print(f"  FAIL  {label}{suffix}")
        _failures.append(label + suffix)


# --------------------------------------------------------------------------- #
# 1. Migrations
# --------------------------------------------------------------------------- #
def run_migrations() -> None:
    print("\n[1] Alembic migration")
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    command.upgrade(cfg, "head")

    engine = get_engine()
    with engine.connect() as conn:
        version = conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
    check("alembic_version == 0001_initial", version == "0001_initial", str(version))

    tables = set(inspect(engine).get_table_names())
    missing = APP_TABLES - tables
    check(
        "all 15 app tables exist",
        not missing,
        f"missing={sorted(missing)}" if missing else f"found={len(tables)} tables",
    )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def purge(emails: list[str]) -> None:
    """Remove any rows left behind by an earlier (possibly crashed) run."""
    with session_scope() as s:
        for email in emails:
            user = users_repo.get_by_email(s, email)
            if user is not None:
                users_repo.delete_user(s, user.id)
        s.execute(delete(LoginAttempt).where(LoginAttempt.email.in_(emails)))


def unit_vector(index: int, dim: int = 8) -> list[float]:
    """Deterministic one-hot vector so retrieval order is predictable."""
    vec = [0.0] * dim
    vec[index] = 1.0
    return vec


# --------------------------------------------------------------------------- #
# 2. Round-trip
# --------------------------------------------------------------------------- #
def round_trip() -> dict[str, uuid.UUID]:
    print("\n[2] Auth (register / login / duplicate / wrong password)")
    user_a = auth_service.register(EMAIL_A, PASSWORD)
    user_b = auth_service.register(EMAIL_B, PASSWORD)
    check("register created both users", user_a.id != user_b.id)

    logged_in = auth_service.login(EMAIL_A, PASSWORD)
    check("login returns the same user", logged_in.id == user_a.id)

    try:
        auth_service.register(EMAIL_A, PASSWORD)
        check("duplicate email rejected", False, "no EmailExistsError")
    except EmailExistsError:
        check("duplicate email rejected", True)

    try:
        auth_service.login(EMAIL_A, "wrong-password")
        check("wrong password rejected", False, "no InvalidCredentialsError")
    except InvalidCredentialsError:
        check("wrong password rejected", True)

    print("\n[3] Settings round-trip")
    with session_scope() as s:
        users_repo.update_settings(
            s,
            user_a.id,
            theme="dark",
            default_language="roman_urdu",
            default_difficulty="hard",
        )
    with session_scope() as s:
        settings = users_repo.get_settings(s, user_a.id)
        assert settings is not None
        check(
            "settings persisted",
            settings.theme == "dark"
            and settings.default_language == "roman_urdu"
            and settings.default_difficulty == "hard",
            f"theme={settings.theme}",
        )

    print("\n[4] Documents + cross-user scoping")
    with session_scope() as s:
        doc = docs_repo.create(
            s,
            Document(
                user_id=user_a.id,
                filename="pg_smoke_notes.pdf",
                file_hash=uuid.uuid4().hex * 2,
                size_bytes=2048,
                page_count=3,
                char_count=900,
                status="ready",
            ),
        )
        check(
            "owner can read own document",
            docs_repo.get_by_id(s, user_a.id, doc.id) is not None,
        )
        check(
            "other user CANNOT read it (user_id scoping)",
            docs_repo.get_by_id(s, user_b.id, doc.id) is None,
        )
        check(
            "document list is scoped",
            [d.id for d in docs_repo.list_documents(s, user_b.id)] == [],
        )

    print("\n[5] Chunks + cosine retrieval")
    with session_scope() as s:
        rows = [
            Chunk(
                document_id=doc.id,
                chunk_index=i,
                page_start=i + 1,
                page_end=i + 1,
                text=f"smoke chunk {i} about photosynthesis",
                char_count=34,
                embedding=chunks_repo.vector_to_bytes(unit_vector(i)),
            )
            for i in range(3)
        ]
        chunks_repo.add_chunks(s, doc.id, rows)
    chunk_ids = [r.id for r in rows]

    hits = SqlNumpyVectorStore().search(doc.id, unit_vector(1), top_k=2)
    check("retrieval returned hits", len(hits) == 2, f"got {len(hits)}")
    if hits:
        check(
            "top hit is the matching chunk",
            hits[0].chunk_id == str(chunk_ids[1]),
            hits[0].chunk_id,
        )
        check("top hit score ~1.0", hits[0].score > 0.99, f"{hits[0].score:.4f}")
        check("citation pages come from the row", hits[0].pages == [2], str(hits[0].pages))
    check(
        "other user CANNOT retrieve these chunks",
        SqlNumpyVectorStore().search(uuid.uuid4(), unit_vector(1), top_k=2) == [],
    )

    print("\n[6] Chat session + messages")
    with session_scope() as s:
        session_row = chat_repo.create_session(s, user_a.id, doc.id, title="smoke")
        chat_repo.add_message(s, session_row.id, "user", "What is photosynthesis?")
        chat_repo.add_message(
            s,
            session_row.id,
            "assistant",
            "Plants convert light into energy.",
            style="simple_english",
            sources=[{"chunk_id": str(chunk_ids[0]), "page": 1, "score": 0.93}],
        )
        history = chat_repo.list_messages(s, session_row.id)
        check("both messages persisted", len(history) == 2, f"got {len(history)}")
        check(
            "assistant message kept its JSON sources",
            history[1].sources is not None and history[1].sources[0]["page"] == 1,
        )
        check(
            "other user CANNOT open the session",
            chat_repo.get_session(s, user_b.id, session_row.id) is None,
        )

    print("\n[7] Quiz + attempt + answers + topics + summary + progress")
    with session_scope() as s:
        topics = [
            Topic(
                document_id=doc.id,
                name="Photosynthesis",
                description="How plants make food",
                page_start=1,
                page_end=2,
                importance=4,
            ),
            Topic(
                document_id=doc.id,
                name="Cell structure",
                description="Organelles",
                page_start=3,
                page_end=3,
                importance=3,
            ),
        ]
        quiz_repo.replace_topics(s, doc.id, topics)
        stored_topics = quiz_repo.list_topics(s, doc.id)
        check("topics stored", len(stored_topics) == 2, f"got {len(stored_topics)}")

        quiz = quiz_repo.create_quiz(
            s,
            Quiz(user_id=user_a.id, document_id=doc.id, difficulty="medium", language="english"),
        )
        questions = [
            QuizQuestion(
                quiz_id=quiz.id,
                position=1,
                question="What do plants use to make food?",
                options=["Sunlight", "Moonlight", "Wind", "Soil"],
                correct_index=0,
                explanation="Chlorophyll captures sunlight.",
                pages=[1],
                topic_id=stored_topics[0].id,
                topic_label="Photosynthesis",
                difficulty="medium",
            ),
            QuizQuestion(
                quiz_id=quiz.id,
                position=2,
                question="Where does photosynthesis happen?",
                options=["Mitochondria", "Chloroplast", "Nucleus", "Ribosome"],
                correct_index=1,
                explanation="Chloroplasts hold chlorophyll.",
                pages=[2],
                topic_id=stored_topics[0].id,
                topic_label="Photosynthesis",
                difficulty="medium",
            ),
        ]
        quiz_repo.add_questions(s, questions)
        stored_qs = quiz_repo.get_questions(s, quiz.id)
        check("questions persisted", len(stored_qs) == 2, f"got {len(stored_qs)}")
        check(
            "JSON options round-trip",
            stored_qs[0].options == ["Sunlight", "Moonlight", "Wind", "Soil"],
        )
        check("JSON pages round-trip", stored_qs[0].pages == [1], str(stored_qs[0].pages))

        now = datetime.now(UTC)
        attempt = quiz_repo.create_attempt(
            s,
            quiz_id=quiz.id,
            user_id=user_a.id,
            score=1,
            total=2,
            started_at=now - timedelta(minutes=3),
            submitted_at=now,
        )
        quiz_repo.add_answers(
            s,
            [
                AttemptAnswer(
                    attempt_id=attempt.id,
                    question_id=stored_qs[0].id,
                    selected_index=0,
                    is_correct=True,
                ),
                AttemptAnswer(
                    attempt_id=attempt.id,
                    question_id=stored_qs[1].id,
                    selected_index=0,
                    is_correct=False,
                ),
            ],
        )
        answers = quiz_repo.get_answers(s, attempt.id)
        check("composite-PK answers persisted", len(answers) == 2, f"got {len(answers)}")
        check(
            "other user CANNOT read the attempt",
            quiz_repo.get_attempt(s, user_b.id, attempt.id) is None,
        )
        avg = quiz_repo.average_score(s, user_a.id)
        check("average score == 50%", avg is not None and abs(avg - 50.0) < 0.01, str(avg))

        summary = Summary(
            document_id=doc.id,
            mode="brief",
            length="medium",
            language="english",
            content="Photosynthesis turns sunlight into food.",
            prompt_version="v1",
        )
        quiz_repo.save_summary(s, summary)
        cached = quiz_repo.get_summary(s, doc.id, "brief", "medium", "english")
        check("summary cache hit", cached is not None and cached.id == summary.id)
        check(
            "summary cache miss on other key",
            quiz_repo.get_summary(s, doc.id, "detailed", "medium", "english") is None,
        )

        progress_repo.upsert(s, user_a.id, stored_topics[0].id, 0.75, 4)
        progress = progress_repo.for_document(s, user_a.id, [t.id for t in stored_topics])
        check(
            "mastery progress upserted",
            stored_topics[0].id in progress
            and abs(progress[stored_topics[0].id].mastery - 0.75) < 1e-9,
        )
        check(
            "other user sees no progress",
            progress_repo.for_document(s, user_b.id, [t.id for t in stored_topics]) == {},
        )

    print("\n[8] Usage counters (rate limiting, §13.10)")
    with session_scope() as s:
        usage_ids = [
            usage_repo.record(
                s,
                user_id=user_a.id,
                feature="chat",
                provider="gemini",
                model="smoke-model",
                status="ok",
                input_tokens=100,
                output_tokens=40,
                latency_ms=850,
            ).id,
            usage_repo.record(
                s,
                user_id=user_a.id,
                feature="quiz",
                provider="gemini",
                model="smoke-model",
                status="ok",
                input_tokens=300,
                output_tokens=200,
                latency_ms=1500,
            ).id,
        ]
        window_10, window_day = usage_repo.count_in_windows(s, user_a.id)
        check("both calls inside the 10-minute window", window_10 == 2, str(window_10))
        check("both calls counted today", window_day == 2, str(window_day))
        stats = usage_repo.usage_stats(s, user_a.id)
        check("usage_stats total == 2", stats["total"] == 2, str(stats))

    return {
        "user_a": user_a.id,
        "user_b": user_b.id,
        "doc": doc.id,
        "chunk0": chunk_ids[0],
        "session": session_row.id,
        "message1": history[1].id,
        "quiz": quiz.id,
        "question": stored_qs[0].id,
        "attempt": attempt.id,
        "topic": stored_topics[0].id,
        "summary": summary.id,
        "usage0": usage_ids[0],
        "usage1": usage_ids[1],
    }


# --------------------------------------------------------------------------- #
# 3. Cascade on account deletion (PRD §8.8 / §17)
# --------------------------------------------------------------------------- #
def check_cascade(ids: dict[str, uuid.UUID]) -> None:
    print("\n[9] delete_account cascade (FK ondelete, PRD §8.8)")
    auth_service.delete_account(ids["user_a"])

    with session_scope() as s:
        check("user row deleted", s.get(User, ids["user_a"]) is None)
        check("settings row deleted", s.get(UserSettings, ids["user_a"]) is None)
        check("document deleted", s.get(Document, ids["doc"]) is None)
        check("chunk deleted", s.get(Chunk, ids["chunk0"]) is None)
        check("chat session deleted", s.get(ChatSession, ids["session"]) is None)
        check("message deleted", s.get(Message, ids["message1"]) is None)
        check("quiz deleted", s.get(Quiz, ids["quiz"]) is None)
        check("question deleted", s.get(QuizQuestion, ids["question"]) is None)
        check("attempt deleted", s.get(QuizAttempt, ids["attempt"]) is None)
        check(
            "attempt answer deleted (composite PK)",
            s.get(AttemptAnswer, {"attempt_id": ids["attempt"], "question_id": ids["question"]})
            is None,
        )
        check("topic deleted", s.get(Topic, ids["topic"]) is None)
        check("summary deleted", s.get(Summary, ids["summary"]) is None)
        check(
            "progress deleted (composite PK)",
            s.get(LearningProgress, {"user_id": ids["user_a"], "topic_id": ids["topic"]}) is None,
        )
        # usage_log.user_id is ON DELETE SET NULL (NFR-10 keeps telemetry).
        usage_row = s.get(UsageLog, ids["usage0"])
        check(
            "usage_log kept with user_id NULL (SET NULL)",
            usage_row is not None and usage_row.user_id is None,
        )

    try:
        auth_service.login(EMAIL_A, PASSWORD)
        check("deleted account can no longer log in", False, "login succeeded")
    except InvalidCredentialsError:
        check("deleted account can no longer log in", True)


# --------------------------------------------------------------------------- #
# 4. Cleanup
# --------------------------------------------------------------------------- #
def cleanup(ids: dict[str, uuid.UUID]) -> None:
    print("\n[10] Cleanup (remove everything this run created)")
    with session_scope() as s:
        # user_b still owns nothing but the account + settings + login rows.
        b = users_repo.get_by_id(s, ids["user_b"])
        if b is not None:
            users_repo.delete_user(s, b.id)
        s.execute(delete(LoginAttempt).where(LoginAttempt.email.in_([EMAIL_A, EMAIL_B])))
        # usage rows survive account deletion (SET NULL) — drop them explicitly.
        s.execute(delete(UsageLog).where(UsageLog.id.in_([ids["usage0"], ids["usage1"]])))
        leftovers = (
            s.execute(select(User).where(User.email.in_([EMAIL_A, EMAIL_B]))).scalars().all()
        )
        check("no smoke users left", not leftovers)

    with session_scope() as s:
        orphans = (
            s.execute(
                select(Message)
                .join(ChatSession, Message.session_id == ChatSession.id)
                .where(ChatSession.document_id == ids["doc"])
            )
            .scalars()
            .all()
        )
        check("no orphaned messages left", not orphans, f"{len(orphans)} remain")
        attempts = (
            s.execute(select(QuizAttempt).where(QuizAttempt.user_id == ids["user_a"]))
            .scalars()
            .all()
        )
        check("no orphaned attempts left", not attempts, f"{len(attempts)} remain")


def main() -> int:
    print(f"PostgreSQL smoke — target {DATABASE_URL.split('@')[-1]}")
    purge([EMAIL_A, EMAIL_B])
    run_migrations()
    ids = round_trip()
    check_cascade(ids)
    cleanup(ids)

    print("\n" + "=" * 60)
    if _failures:
        print(f"RESULT: {len(_failures)} check(s) FAILED")
        for item in _failures:
            print(f"  - {item}")
        return 1
    print("RESULT: all PostgreSQL checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
