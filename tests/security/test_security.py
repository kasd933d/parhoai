"""Security helper tests (PRD §18.3 password policy, §18.4 filename sanitisation)."""

from __future__ import annotations

from app.core.security import (
    hash_password,
    normalize_email,
    sanitize_filename,
    validate_email,
    validate_password,
    verify_password,
)


# --------------------------------------------------------------------------- #
# Password policy (FR-AUTH-1)
# --------------------------------------------------------------------------- #
def test_password_too_short() -> None:
    assert validate_password("Ab1") is not None


def test_password_no_digit() -> None:
    assert validate_password("Abcdefgh") is not None


def test_password_no_letter() -> None:
    assert validate_password("12345678") is not None


def test_password_too_long() -> None:
    assert validate_password("A1" + "x" * 130) is not None


def test_valid_password() -> None:
    assert validate_password("Study2026") is None


# --------------------------------------------------------------------------- #
# Hashing (FR-AUTH-3)
# --------------------------------------------------------------------------- #
def test_hash_differs_from_password() -> None:
    h = hash_password("Study2026")
    assert h != "Study2026"
    assert "Study2026" not in h


def test_verify_roundtrip() -> None:
    h = hash_password("Study2026")
    assert verify_password("Study2026", h) is True
    assert verify_password("wrongpass1", h) is False


def test_verify_never_raises_on_bad_hash() -> None:
    assert verify_password("x", "not-a-hash") is False
    assert verify_password("x", "") is False


def test_bcrypt_cost_at_least_12() -> None:
    """FR-AUTH-3: cost >= 12 (bcrypt hash format $2b$<cost>$...)."""
    h = hash_password("Study2026")
    cost = int(h.split("$")[2])
    assert cost >= 12


# --------------------------------------------------------------------------- #
# Email (FR-AUTH-2)
# --------------------------------------------------------------------------- #
def test_email_normalisation() -> None:
    assert normalize_email("  User@Example.COM ") == "user@example.com"


def test_email_validation() -> None:
    assert validate_email("a@b.co") is None
    assert validate_email("") is not None
    assert validate_email("nope") is not None
    assert validate_email("a@" + "x" * 250 + ".com") is not None


# --------------------------------------------------------------------------- #
# Filename sanitisation (SEC-3, §18.4 item 3)
# --------------------------------------------------------------------------- #
def test_path_traversal_stripped() -> None:
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename("..\\..\\windows\\system32\\evil.pdf") == "evil.pdf"


def test_script_filename_sanitised() -> None:
    out = sanitize_filename("<script>alert(1)</script>.pdf")
    assert "<script>" not in out
    assert out.endswith(".pdf")


def test_empty_filename_fallback() -> None:
    assert sanitize_filename("") == "document.pdf"
    assert sanitize_filename("...") == "document.pdf"


def test_long_filename_truncated() -> None:
    out = sanitize_filename("a" * 300 + ".pdf")
    assert len(out) <= 255
    assert out.endswith(".pdf")


def test_control_chars_removed() -> None:
    out = sanitize_filename("bad\x00name\n.pdf")
    assert "\x00" not in out and "\n" not in out
