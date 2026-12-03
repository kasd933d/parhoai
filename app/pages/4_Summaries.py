"""Summaries page (PRD §11.3 E, §8.4).

Controls: mode, length, language → Generate / Regenerate.
Output card: Markdown + copy + download (.md). Cache-aware.
"""

from __future__ import annotations

import streamlit as st

from app.core.errors import ParhoError
from app.core.types import LANGUAGE_LABELS, Style, SummaryLength, SummaryMode
from app.services import summary_service
from app.ui import components, state

st.set_page_config(page_title="Summaries — ParhoAI", page_icon="📝", layout="wide")

user_id = state.require_login()

MODE_LABELS = {
    SummaryMode.SHORT: "Short (≈100–150 words)",
    SummaryMode.DETAILED: "Detailed (structured)",
    SummaryMode.KEY_POINTS: "Key points",
    SummaryMode.REVISION_NOTES: "Revision notes",
    SummaryMode.TOPICS: "Important topics",
}


def main() -> None:
    """Render the Summaries page."""
    components.brand_header("Smart Summarizer")
    st.markdown('<div class="ph-page-title">Summaries</div>', unsafe_allow_html=True)
    st.markdown('<p class="ph-subtitle">Turn your document into revision-ready notes.</p>',
                unsafe_allow_html=True)

    document_id = state.get_active_document_id()
    if document_id is None:
        components.empty_state(
            title="No document selected",
            message="Choose a document to summarize.",
            action_label="Go to My Documents",
            action_page="2_Documents.py",
            icon="📝",
        )
        return

    # ---- Controls (FR-SUM-1..4) ----
    c1, c2, c3 = st.columns([2, 1, 1])
    mode_label = c1.selectbox("Mode", list(MODE_LABELS.values()), key="sum_mode")
    mode = next(m for m, label in MODE_LABELS.items() if label == mode_label)
    length_label = c2.selectbox("Length", ["Short", "Medium", "Long"], key="sum_length",
                                index=1)
    length = SummaryLength(length_label.lower())
    lang_key = c3.selectbox(
        "Language", list(LANGUAGE_LABELS.keys()), format_func=lambda k: LANGUAGE_LABELS[k],
        key="sum_lang", index=0,
    )
    style = Style(language=lang_key)  # type: ignore[arg-type]

    gen, regen = st.columns([1, 1])
    generate = gen.button("✨ Generate", type="primary", use_container_width=True,
                          key="sum_generate")
    regenerate = regen.button("🔁 Regenerate (bypass cache)", use_container_width=True,
                              key="sum_regen")

    if not (generate or regenerate):
        # Show cached content if we already produced one this session.
        cached = st.session_state.get("summary_output")
        if cached and st.session_state.get("summary_key") == _key(document_id, mode, length, style):
            _render_output(cached, mode, regenerate=False)
        else:
            st.info("Pick a mode and press **Generate** to create a summary.")
        return

    key = _key(document_id, mode, length, style)
    try:
        with st.spinner("Writing your summary…"):
            result = summary_service.summarize(
                user_id, document_id, mode, length, style, force=regenerate
            )
        if result.from_cache and not regenerate:
            st.caption("⚡ Served from cache (same document, mode, length, language).")
        st.session_state["summary_output"] = result.content
        st.session_state["summary_key"] = key
        _render_output(result.content, mode, regenerate=True)
    except ParhoError as exc:
        st.error(exc.user_message)
    except Exception:  # noqa: BLE001
        from app.core.logging import new_correlation_id

        st.error(f"Unexpected error (ref: {new_correlation_id()}). Please try again.")


def _key(document_id, mode: SummaryMode, length: SummaryLength, style: Style) -> str:
    """Cache key mirror for session display."""
    return f"{document_id}:{mode.value}:{length.value}:{style.language}"


def _render_output(content: str, mode: SummaryMode, regenerate: bool) -> None:
    """Output card with Markdown, copy and .md download (FR-SUM-6)."""
    st.markdown(
        '<div class="ph-card"><div style="display:flex;justify-content:space-between;'
        'align-items:center;">'
        f'<strong>{MODE_LABELS[mode]}</strong></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(content)

    col1, col2 = st.columns(2)
    if col1.button("📋 Copy to clipboard", key="sum_copy", use_container_width=True):
        st.code(content, language=None)  # selectable fallback (Streamlit has no clipboard API)
        components.toast_success("Shown above — select and copy (Ctrl+C).")
    col2.download_button(
        "⬇️ Download .md",
        data=content,
        file_name=f"parhoai-summary-{mode.value}.md",
        mime="text/markdown",
        use_container_width=True,
        key="sum_download",
    )


main()
