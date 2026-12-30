"""Settings and live backend diagnostics view."""

from __future__ import annotations

import streamlit as st

from frontend.api_client import APIClientError, RepoMindAPIClient


def render_settings(client: RepoMindAPIClient) -> None:
    st.markdown("## Settings & System Diagnostics")
    st.caption(f"Backend API URL: `{client.base_url}`")

    try:
        cfg = client.get_config_status()
    except APIClientError as exc:
        st.error(f"Backend unreachable: {exc.message}")
        return

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### AI & Model Configuration")
        gemini_status = "Configured" if cfg.get("gemini_configured") else "Missing GEMINI_API_KEY"
        st.markdown(f"- **Gemini API Key:** `{gemini_status}`")
        st.markdown(f"- **Gemini Model:** `{cfg.get('chat_model')}`")
        st.markdown(f"- **Embedding Provider:** `{cfg.get('embedding_provider', 'huggingface')}`")
        st.markdown(f"- **Embedding Model:** `{cfg.get('embedding_model')}`")
        st.markdown(f"- **Embedding Device / Dim:** `{cfg.get('embedding_device', 'cpu')} / {cfg.get('embedding_dimension', 384)}-dim`")
        st.markdown(f"- **Vector Store Backend:** `{cfg.get('vector_backend', 'chromadb')}`")
        st.markdown(f"- **Default RAG top-k:** `{cfg.get('rag_top_k')}`")
    with c2:
        st.markdown("#### Ingestion & Limits")
        gh_status = "Configured" if cfg.get("github_token_configured") else "Not set (public repos only)"
        st.markdown(f"- **Default GitHub Token:** `{gh_status}`")
        st.markdown(f"- **Max File Size:** `{cfg.get('max_file_size_kb')} KB`")
        st.markdown(f"- **Max Files Analyzed:** `{cfg.get('max_files_analyzed')}`")
        st.markdown(f"- **App Version:** `{cfg.get('version')}`")

    if not cfg.get("gemini_configured"):
        st.warning(
            "Gemini-powered summaries, architecture analysis, code reviews, documentation, and RAG chat answers "
            "require a Gemini API key. Local embeddings and RAG indexing work with zero API key. "
            "Copy `.env.example` to `.env`, set `GEMINI_API_KEY`, and restart the backend server."
        )

    st.markdown("#### Local Execution Commands")
    st.code(
        "# Terminal 1 - Backend\n"
        "uv run uvicorn backend.main:app --reload\n\n"
        "# Terminal 2 - Frontend\n"
        "uv run streamlit run frontend/app.py",
        language="bash",
    )
