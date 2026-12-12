"""My Documents / Upload page (PRD §11.3 C).

Drag-and-drop uploader with rules text, processing panel with step status,
document cards with status badges, Open/Delete actions, inline §17 errors.
"""

from __future__ import annotations

import html

import streamlit as st

from app.core.errors import DuplicateDocumentError, ParhoError
from app.core.types import DocumentStatus
from app.services import document_service
from app.ui import components, state

st.set_page_config(page_title="My Documents — ParhoAI", page_icon="📄", layout="wide")

user_id = state.require_login()


def _upload_panel() -> None:
    """Uploader + validation + processing status (FR-DOC-1..6)."""
    from app.core.config import get_settings

    settings = get_settings()
    st.markdown(
        f"""
        <div class="ph-card">
          <h2 style="margin-top:0;">Upload a PDF</h2>
          <p class="ph-subtitle">PDF, up to {settings.max_upload_mb} MB, up to
          {settings.max_pages} pages, text-based only (scanned PDFs are rejected for now).</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    uploaded = st.file_uploader(
        "Choose a PDF",
        type=["pdf"],
        key="pdf_uploader",
        label_visibility="collapsed",
    )
    st.caption(
        "Privacy: your document text is processed by an AI provider to answer "
        "your questions. The original file is not stored after indexing."
    )

    if uploaded is None:
        return

    data = uploaded.getvalue()
    name = uploaded.name

    if st.button("Process PDF", type="primary", key="process_pdf_btn"):
        try:
            with st.status("Processing your PDF…", expanded=True) as status:

                def progress(stage: str, detail: str) -> None:
                    st.write(f"**{stage}** — {detail}")

                document = document_service.ingest_pdf(user_id, name, data, progress_cb=progress)
                status.update(label=f"{document.filename} is ready!", state="complete")
            components.toast_success("Document indexed and ready.")
            st.session_state["pending_open_doc"] = str(document.id)
            st.rerun()
        except DuplicateDocumentError as exc:
            st.warning(f"{exc.user_message} Opening the existing copy instead.")
            if exc.existing_document_id:
                import uuid as _uuid

                state.set_active_document(_uuid.UUID(exc.existing_document_id))
                st.rerun()
        except ParhoError as exc:
            st.error(exc.user_message)
        except Exception:  # noqa: BLE001 - unknown error with correlation id (§17)
            from app.core.logging import new_correlation_id

            ref = new_correlation_id()
            st.error(f"Unexpected error (ref: {ref}). Please try again.")


def _document_card(doc) -> None:  # type: ignore[no-untyped-def]
    """One document card: name, pages, date, status, actions (PRD §11.3 C)."""
    active = state.get_active_document_id() == doc.id
    border = "2px solid var(--ph-primary)" if active else "1px solid var(--ph-border)"
    created = doc.created_at.strftime("%d %b %Y, %H:%M") if doc.created_at else ""
    pages = f"{doc.page_count} pages" if doc.page_count else "—"
    st.markdown(
        f"""
        <div class="ph-card" style="border:{border};">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap;">
            <strong style="font-size:1.02rem;">{doc.filename}</strong>
            {components.status_badge(doc.status)}
          </div>
          <div class="ph-subtitle" style="font-size:.85rem;margin-top:4px;">
            {pages} · {created} {f"· {doc.char_count:,} chars" if doc.char_count else ""}
          </div>
          {f'<div class="ph-field-error">{components.icon("warn", size=15)}<span>{html.escape(doc.error_message)}</span></div>' if doc.status == "failed" and doc.error_message else ""}
          {('<span class="ph-badge ph-badge-info">Active</span>' if active else "")}
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns([1, 1, 1])
    ready = doc.status == DocumentStatus.READY.value
    if col1.button("Open", key=f"open_{doc.id}", disabled=not ready, use_container_width=True):
        state.set_active_document(doc.id)
        st.session_state["pending_page"] = "3_Chat.py"
        st.rerun()
    if ready and col2.button(
        "Set active", key=f"act_{doc.id}", disabled=active, use_container_width=True
    ):
        state.set_active_document(doc.id)
        st.rerun()
    if col3.button("Delete", key=f"del_{doc.id}", use_container_width=True):
        st.session_state["confirm_delete"] = str(doc.id)
        st.rerun()

    # Delete confirmation (PRD §11.3 C: delete with confirm)
    if st.session_state.get("confirm_delete") == str(doc.id):
        st.warning(f"Delete “{doc.filename}” and ALL its chats, quizzes and progress?")
        c1, c2 = st.columns(2)
        if c1.button("Yes, delete", key=f"yes_del_{doc.id}", type="primary"):
            try:
                document_service.delete_document(user_id, doc.id)
                if state.get_active_document_id() == doc.id:
                    state.set_active_document(None)
                del st.session_state["confirm_delete"]
                components.toast_success("Document deleted.")
                st.rerun()
            except ParhoError as exc:
                st.error(exc.user_message)
        if c2.button("Cancel", key=f"no_del_{doc.id}"):
            del st.session_state["confirm_delete"]
            st.rerun()


def main() -> None:
    """Render the Documents page."""
    components.brand_header("PDF library")
    st.markdown('<h1 class="ph-page-title">My Documents</h1>', unsafe_allow_html=True)
    st.markdown(
        '<p class="ph-subtitle">Upload PDFs and manage your study material.</p>',
        unsafe_allow_html=True,
    )

    _upload_panel()
    st.divider()

    documents = document_service.list_documents(user_id)
    if not documents:
        components.empty_state(
            title="No documents yet",
            message="Upload your first PDF above to start studying with ParhoAI.",
            icon_name="doc",
        )
        return

    st.markdown(f"**{len(documents)} document(s)**")
    for doc in documents:
        _document_card(doc)
        st.write("")


main()
