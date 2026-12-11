"""Reusable UI components (PRD §11.1).

These helpers emit static, trusted HTML templates only — dynamic/user text is
passed through Streamlit's own sanitising renderers (SEC-8).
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


def brand_header(subtitle: str | None = None) -> None:
    """Render the ParhoAI wordmark header."""
    st.markdown(
        '<div class="ph-brand">Parho<span>AI</span></div>'
        + (f'<div class="ph-subtitle">{html.escape(subtitle)}</div>' if subtitle else ""),
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    """Return HTML for a document status badge (PRD §11.3 C)."""
    label, css = _STATUS_BADGES.get(status, (status.title(), "ph-badge-muted"))
    return f'<span class="ph-badge {css}">{html.escape(label)}</span>'


def metric_card(label: str, value: str | int | float, icon: str = "") -> None:
    """Dashboard metric card (PRD §11.3 B)."""
    icon_html = f"{icon} " if icon else ""
    st.markdown(
        f"""
        <div class="ph-card ph-metric">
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
    icon: str = "📭",
) -> None:
    """Empty/error state block (PRD §11.5). Action uses Streamlit button (SEC-8)."""
    st.markdown(
        f"""
        <div class="ph-empty">
          <div class="ph-empty-icon" aria-hidden="true">{icon}</div>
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
              stroke="var(--ph-border)" stroke-width="10"/>
      <circle cx="{center}" cy="{center}" r="{radius}" fill="none"
              stroke="var(--ph-primary)" stroke-width="10" stroke-linecap="round"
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
    st.toast(f"✅ {message}")
