"""ParhoAI exception hierarchy (PRD §15, §17).

Every error shown to a user carries a safe ``user_message`` (SEC-10: no stack
traces, SQL, file paths or payloads). Pages catch :class:`ParhoError` and
display ``user_message``; unknown exceptions get a correlation ID.
"""

from __future__ import annotations


class ParhoError(Exception):
    """Base class for all expected application errors."""

    #: Safe message shown in the UI.
    user_message: str = "Something went wrong. Please try again."
    #: Stable machine code (used in logs and tests).
    code: str = "parho_error"

    def __init__(self, user_message: str | None = None, *, code: str | None = None) -> None:
        msg = user_message or self.user_message
        super().__init__(msg)
        self.user_message = msg
        if code:
            self.code = code


# --------------------------------------------------------------------------- #
# Authentication (PRD §8.1, §17)
# --------------------------------------------------------------------------- #
class ValidationError(ParhoError):
    """Input failed validation (password policy, email format, lengths)."""

    user_message = "Please check your input and try again."
    code = "validation_error"


class EmailExistsError(ParhoError):
    user_message = "An account with this email already exists."
    code = "email_exists"


class InvalidCredentialsError(ParhoError):
    # Deliberately identical for wrong email and wrong password (FR-AUTH-4).
    user_message = "Invalid email or password"
    code = "invalid_credentials"


class RateLimitedError(ParhoError):
    user_message = "Too many attempts. Please try again in 15 minutes."
    code = "rate_limited"


# --------------------------------------------------------------------------- #
# Documents (PRD §8.2, §17)
# --------------------------------------------------------------------------- #
class UnsupportedFileError(ParhoError):
    user_message = "Only PDF files are supported."
    code = "unsupported_file"


class FileTooLargeError(ParhoError):
    user_message = "This file is larger than the limit. Please upload a smaller PDF or split it."
    code = "file_too_large"


class TooManyPagesError(ParhoError):
    user_message = "This PDF has too many pages. Please upload a shorter part."
    code = "too_many_pages"


class CorruptPdfError(ParhoError):
    user_message = "We couldn't read this PDF. It may be damaged. Try re-saving it as a PDF."
    code = "corrupt_pdf"


class EncryptedPdfError(ParhoError):
    user_message = "This PDF is password-protected. Remove the password and upload again."
    code = "encrypted_pdf"


class EmptyPdfError(ParhoError):
    user_message = "This PDF has no readable text."
    code = "empty_pdf"


class ScannedPdfError(ParhoError):
    user_message = (
        "This looks like a scanned PDF (images only). ParhoAI needs selectable text. "
        "OCR support is coming later."
    )
    code = "scanned_pdf"


class DuplicateDocumentError(ParhoError):
    """Raised with the existing document id so the UI can offer to open it."""

    user_message = "You already uploaded this file."
    code = "duplicate_document"

    def __init__(
        self, user_message: str | None = None, *, existing_document_id: str | None = None
    ) -> None:
        super().__init__(user_message)
        self.existing_document_id = existing_document_id


class QuotaExceededError(ParhoError):
    user_message = "You've reached the limit of documents. Delete one to add another."
    code = "quota_exceeded"


class DocumentNotReadyError(ParhoError):
    user_message = "This document is still being processed. Please wait a moment."
    code = "document_not_ready"


class EmbeddingError(ParhoError):
    user_message = "Indexing failed. Press Retry."
    code = "embedding_error"


class DatabaseError(ParhoError):
    """Storage-layer failure (§17 "DB failure" row): rollback + safe message."""

    user_message = "Something went wrong saving your data. Please try again."
    code = "database_error"


# --------------------------------------------------------------------------- #
# Generic lookups & AI (PRD §15, §17)
# --------------------------------------------------------------------------- #
class NotFoundError(ParhoError):
    """Object missing OR owned by another user (SEC-6: never distinguish)."""

    user_message = "Not found."
    code = "not_found"


class InputTooLongError(ParhoError):
    user_message = "Your message is too long (max 2,000 characters)."
    code = "input_too_long"


class AIUnavailableError(ParhoError):
    user_message = "Couldn't reach the AI service. Check your connection and try again."
    code = "ai_unavailable"


class AIRateLimitedError(ParhoError):
    user_message = "The AI service is busy. Please try again in a minute."
    code = "ai_rate_limited"


class AIQuotaExceededError(ParhoError):
    user_message = "Today's AI limit has been reached. Please try again later."
    code = "ai_quota_exceeded"


class EmptyAIResponseError(ParhoError):
    user_message = "The AI returned an empty answer. Please try again."
    code = "ai_empty_response"


class QuizGenerationError(ParhoError):
    user_message = "Couldn't build the quiz this time. Please try again."
    code = "quiz_generation_error"


class ProviderNotConfiguredError(ParhoError):
    """Missing API key / provider config — owner-facing, never leaks values."""

    user_message = "AI provider is not configured. Set the API key in your environment."
    code = "provider_not_configured"
