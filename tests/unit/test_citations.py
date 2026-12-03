"""Citation parser tests (PRD §18.3, AC-CHAT-4)."""

from __future__ import annotations

from app.ai.rag.citations import (
    extract_pages,
    force_citations,
    has_valid_citation,
    validate_citations,
)


def test_extract_single_page() -> None:
    assert extract_pages("Photosynthesis happens in leaves [p.4].") == {4}


def test_extract_multiple_markers() -> None:
    text = "A [p.3] and B [p.7] and C [p. 12]."
    assert extract_pages(text) == {3, 7, 12}


def test_extract_range_and_list() -> None:
    assert extract_pages("see [pp. 4-6] and [p.9, p.11]") == {4, 5, 6, 9, 11}


def test_no_markers() -> None:
    assert extract_pages("no citations here") == set()


def test_validate_keeps_valid_strips_invalid() -> None:
    text = "Fact one [p.4]. Fact two [p.99]."
    cleaned, valid, stripped = validate_citations(text, allowed_pages={4, 5})
    assert valid == {4}
    assert stripped == [99]
    assert "[p.4]" in cleaned
    assert "[p.99]" not in cleaned


def test_validate_drops_marker_entirely_when_all_invalid() -> None:
    cleaned, valid, stripped = validate_citations("Claim [p.42].", allowed_pages={1})
    assert valid == set()
    assert stripped == [42]
    assert "[p.42]" not in cleaned


def test_validate_no_citations_passthrough() -> None:
    text = "Just an answer with no citations."
    cleaned, valid, stripped = validate_citations(text, allowed_pages={1})
    assert cleaned == text
    assert valid == set() and stripped == []


def test_has_valid_citation() -> None:
    assert has_valid_citation("x [p.2]", {2}) is True
    assert has_valid_citation("x [p.2]", {3}) is False
    assert has_valid_citation("x", {2}) is False


def test_force_citations_appends_sources() -> None:
    out = force_citations("Answer text.", [3, 5])
    assert out.endswith("[p.3], [p.5]_")
    assert "Answer text." in out


def test_force_citations_empty_pages_returns_text() -> None:
    assert force_citations("Answer.", []) == "Answer."
