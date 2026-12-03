"""Repository layer — the only place SQL queries are written (PRD §12.3 rule 4).

Every function that touches user-owned data takes ``user_id`` explicitly.
"""

from app.db.repositories import chat, chunks, documents, progress, quiz, usage, users

__all__ = ["users", "documents", "chunks", "chat", "quiz", "progress", "usage"]
