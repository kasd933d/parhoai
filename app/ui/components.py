"""Reusable UI components (PRD §11.1).

These helpers emit static, trusted HTML templates only — dynamic/user text is
passed through Streamlit's own sanitising renderers (SEC-8).

Icons: one inline SVG line-icon set (``icon``) replaces the old mixed emoji.
Every icon is ``aria-hidden`` and always sits next to a visible text label.
"""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from app.core.types import DocumentStatus

# Status → (label, css class) for status badges (PRD §11.3 C).
_STATUS_BADGES: dict[str, tuple[str, str]] = {
    DocumentStatus.UPLOADED.value: ("Uploaded", "ph-badge-muted"),
    DocumentStatus.EXTRACTING.value: ("Extracting…", "ph-badge-info"),
    DocumentStatus.INDEXING.value: ("Indexing…", "ph-badge-info"),
    DocumentStatus.READY.value: ("Ready", "ph-badge-success"),
    DocumentStatus.FAILED.value: ("Failed", "ph-badge-danger"),
}

# One consistent 24×24 line-icon set (stroke = currentColor, no fills,
# no network requests, no emoji). Unknown names render nothing.
_ICONS: dict[str, str] = {
    "doc": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/>'
    '<path d="M14 3v5h5"/><path d="M9 13h6"/><path d="M9 17h4"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H8l-4 4V5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2z"/>',
    "summary": '<path d="M4 6h16"/><path d="M4 11h16"/><path d="M4 16h10"/>',
    "quiz": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5"/>',
    "cap": '<path d="M22 10 12 5 2 10l10 5 10-5Z"/>'
    '<path d="M6 12.5V17c0 1.7 2.7 3 6 3s6-1.3 6-3v-4.5"/>',
    "upload": '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/>'
    '<path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    "warn": '<path d="M12 3 2.5 20h19L12 3Z"/><path d="M12 10v4"/><path d="M12 17.2h.01"/>',
    "chart": '<path d="M3 20h18"/><path d="M6 20v-6"/><path d="M12 20V7"/><path d="M18 20v-9"/>',
    "target": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/>',
    "book": '<path d="M4 4h6a3 3 0 0 1 3 3v13a3 3 0 0 0-3-3H4Z"/>'
    '<path d="M20 4h-6a3 3 0 0 0-3 3v13a3 3 0 0 1 3-3h6Z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 1.8"/>',
    "user": '<circle cx="12" cy="8" r="3.5"/><path d="M5 20a7 7 0 0 1 14 0"/>',
    "check": '<path d="m4.5 12.5 5 5 10-11"/>',
    "cross": '<path d="M6 6l12 12"/><path d="M18 6 6 18"/>',
    "lock": '<rect x="4" y="10" width="16" height="10" rx="2"/>'
    '<path d="M8 10V7.5a4 4 0 0 1 8 0V10"/>',
}


def icon(name: str, size: int = 18) -> str:
    """Return one inline SVG line icon (aria-hidden — pair with visible text)."""
    paths = _ICONS.get(name)
    if not paths:
        return ""
    return (
        f'<svg class="ph-icon" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true" focusable="false">{paths}</svg>'
    )


def wordmark() -> str:
    """HTML for the ParhoAI wordmark (landing hero — the app uses the sidebar)."""
    return '<div class="ph-brand">Parho<span>AI</span></div>'


def brand_header(subtitle: str | None = None) -> None:
    """Render the mono eyebrow above a page title.

    The wordmark itself lives once, at the top of the sidebar (PRD §11.2) —
    page headers deliberately carry no second copy of it.
    """
    if not subtitle:
        return
    st.markdown(f'<div class="ph-eyebrow">{html.escape(subtitle)}</div>', unsafe_allow_html=True)


def status_badge(status: str) -> str:
    """Return HTML for a document status badge (PRD §11.3 C)."""
    label, css = _STATUS_BADGES.get(status, (status.title(), "ph-badge-muted"))
    return f'<span class="ph-badge {css}">{html.escape(label)}</span>'


def metric_card(
    label: str, value: str | int | float, icon_name: str = "", stagger: int = 0
) -> None:
    """Dashboard metric card (PRD §11.3 B): mono label, big lime figure."""
    icon_html = icon(icon_name) if icon_name else ""
    delay = f' data-stagger="{stagger}"' if stagger else ""
    reveal = " ph-reveal" if stagger else ""
    st.markdown(
        f"""
        <div class="ph-card ph-metric{reveal}"{delay}>
          <div class="ph-metric-label">{icon_html}{html.escape(label)}</div>
          <div class="ph-metric-value">{html.escape(str(value))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def source_chip(page: int) -> str:
    """HTML chip for one page citation (PRD §11.3 D)."""
    return f'<span class="ph-source-chip">p. {page}</span>'


def empty_state(
    title: str,
    message: str,
    action_label: str | None = None,
    action_page: str | None = None,
    icon_name: str = "book",
) -> None:
    """Empty/error state block (PRD §11.5). Action uses Streamlit button (SEC-8)."""
    st.markdown(
        f"""
        <div class="ph-empty">
          <div class="ph-empty-icon" aria-hidden="true">{icon(icon_name, size=34)}</div>
          <h2>{html.escape(title)}</h2>
          <p>{html.escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if action_label and action_page:
        if st.button(action_label, key=f"empty_{action_page}_{title[:20]}"):
            st.session_state["_nav_target"] = action_page
            st.switch_page(f"pages/{action_page}")


def progress_bar(value: float, label: str = "") -> None:
    """Horizontal progress bar; ``value`` in 0..100."""
    value = max(0.0, min(100.0, float(value)))
    st.markdown(
        f"""
        <div class="ph-progress-track" role="progressbar" aria-valuenow="{value:.0f}"
             aria-valuemin="0" aria-valuemax="100" aria-label="{html.escape(label)}">
          <div class="ph-progress-fill" style="width:{value:.1f}%"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def progress_ring(percent: float, size: int = 120) -> str:
    """SVG circular ring for readiness/score (returns HTML string)."""
    percent = max(0.0, min(100.0, float(percent)))
    radius = size // 2 - 10
    circumference = 2 * 3.141592653589793 * radius
    offset = circumference * (1 - percent / 100.0)
    center = size // 2
    return f"""
    <svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" role="img"
         aria-label="{percent:.0f} percent">
      <circle cx="{center}" cy="{center}" r="{radius}" fill="none"
              stroke="var(--ph-border-strong)" stroke-width="10"/>
      <circle cx="{center}" cy="{center}" r="{radius}" fill="none"
              stroke="var(--ph-lime)" stroke-width="10" stroke-linecap="round"
              stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{offset:.1f}"
              transform="rotate(-90 {center} {center})"/>
      <text x="50%" y="54%" text-anchor="middle" font-size="{size // 4}"
            font-weight="700" fill="var(--ph-text)">{percent:.0f}%</text>
    </svg>
    """


def topic_card(
    name: str,
    pages: str,
    status_label: str,
    mastery: float,
    description: str = "",
) -> dict[str, Any]:
    """Study-mode topic card (PRD §11.3 G). Returns button presses."""
    badge_css = "ph-badge-success"
    if mastery < 0.60:
        badge_css = "ph-badge-danger"
    elif mastery < 0.85:
        badge_css = "ph-badge-warning"
    st.markdown(
        f"""
        <div class="ph-card">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
            <strong>{html.escape(name)}</strong>
            <span class="ph-badge {badge_css}">{html.escape(status_label)}</span>
          </div>
          <div class="ph-subtitle" style="font-size:.82rem;">{html.escape(pages)}</div>
          {f'<p style="font-size:.9rem;margin:.4rem 0;">{html.escape(description)}</p>' if description else ""}
          <div class="ph-progress-track" style="margin-top:8px;">
            <div class="ph-progress-fill" style="width:{mastery * 100:.0f}%"></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    return {
        "explain": c1.button("Explain", key=f"ex_{name}", use_container_width=True),
        "revision": c2.button("Revision Q&A", key=f"rev_{name}", use_container_width=True),
        "quiz": c3.button("Practice quiz", key=f"quiz_{name}", use_container_width=True),
    }


def error_card(message: str, ref: str | None = None) -> None:
    """Safe error display with optional correlation reference (PRD §17)."""
    suffix = f" (ref: {ref})" if ref else ""
    st.error(f"{message}{suffix}")


def toast_success(message: str) -> None:
    """Success confirmation for create/delete actions (PRD §11.5)."""
    st.toast(message)
