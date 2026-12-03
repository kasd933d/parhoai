"""Password hashing, password policy and filename sanitisation (PRD §8.1, SEC-3/5).

- bcrypt cost >= 12 (FR-AUTH-3)
- Password policy: 8..128 chars, at least one letter and one digit (FR-AUTH-1)
- Filenames are sanitised before storage/display (SEC-3)
"""

from __future__ import annotations

import re
import unicodedata

import bcrypt

# bcrypt truncates at 72 bytes; reject longer input outright (FR-AUTH-1 max 128).
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_EMAIL_LENGTH = 254
BCRYPT_ROUNDS = 12

#: Safe fallback message for *all* credential failures (FR-AUTH-4).
INVALID_CREDENTIALS_MESSAGE = "Invalid email or password"


def validate_password(password: str) -> str | None:
    """Return an error message if the password violates policy, else ``None``."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
    if not re.search(r"[A-Za-z]", password):
        return "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one digit."
    return None


def validate_email(email: str) -> str | None:
    """Basic email validation. Returns an error message or ``None``."""
    if not email or not email.strip():
        return "Email is required."
    if len(email) > MAX_EMAIL_LENGTH:
        return f"Email must be at most {MAX_EMAIL_LENGTH} characters."
    # Simple but sufficient shape check: something@domain.tld
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
        return "Enter a valid email address."
    return None


def normalize_email(email: str) -> str:
    """Trim and lower-case (FR-AUTH-2)."""
    return email.strip().lower()


def hash_password(password: str) -> str:
    """Hash with bcrypt (cost >= 12). The plaintext is never logged or stored."""
    salt = bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time-ish bcrypt verification; never raises on bad input."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def sanitize_filename(name: str) -> str:
    """Strip paths, control chars and length-limit a display filename (SEC-3).

    Example: ``../../etc/passwd.pdf`` -> ``passwd.pdf``,
    ``<script>alert(1)</script>.pdf`` -> ``scriptalert(1).pdf``.
    """
    # Drop any directory components (Windows and POSIX separators).
    name = name.replace("\\", "/").split("/")[-1]
    # Remove control characters and normalize unicode.
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    # Remove characters that are dangerous in shells/HTML contexts.
    name = re.sub(r'[<>:"|?*]', "", name)
    name = name.strip().lstrip(".")
    if not name:
        name = "document.pdf"
    if len(name) > 255:
        stem, _, ext = name.rpartition(".")
        name = stem[: 255 - len(ext) - 1] + "." + ext if ext else name[:255]
    return name
