"""Interactive RAG Chatbot view with suggested questions and grounded source citations."""

from __future__ import annotations

from typing import List, Optional

import streamlit as st

from frontend.api_client import APIClientError, RepoMindAPIClient

_SUGGESTED_QUESTIONS = [
    "Explain the architecture of this repository.",
    "What are the main entry points and how does the application start?",
    "Which APIs or endpoints are exposed?",
    "Where is configuration or database connectivity handled?",
    "Where is authentication implemented?",
    "How can I add a new feature to this codebase?",
]


def render_chat(client: RepoMindAPIClient, active_record: Optional[dict]) -> None:
    st.markdown("## Repository RAG Chat")
    if active_record is None:
        st.info("Analyze or select a repository first to chat with its codebase.")
        return

    analysis_id = active_record["analysis_id"]
    meta = active_record.get("metadata") or {}
    st.caption(
        f"Grounded Q&A over **{meta.get('full_name')}** · "
        f"Indexed chunks: **{(active_record.get('analysis') or {}).get('stats', {}).get('chunks_indexed', 0)}**"
    )

    if not active_record.get("rag_index_available"):
        st.warning(
            "No vector index exists for this repository. Indexing runs locally using "
            "Sentence Transformers (`all-MiniLM-L6-v2`, CPU, 384-dim) — no OpenAI key required."
        )
        if st.button("Build RAG Vector Index", type="primary", key=f"build_idx_{analysis_id}"):
            with st.spinner("Building local vector index..."):
                try:
                    res = client.build_index(analysis_id)
                    st.success(res.get("message", "Index built!"))
                    st.rerun()
                except APIClientError as exc:
                    st.error(exc.message)
        return

    top_k = st.slider(
        "Retrieved code chunks (top-k)",
        min_value=2,
        max_value=20,
        value=8,
        key=f"chat_topk_{analysis_id}",
    )

    history_key = f"chat_history_{analysis_id}"
    if history_key not in st.session_state:
        st.session_state[history_key] = []
    history: List[dict] = st.session_state[history_key]

    # Suggested Questions
    if not history:
        st.markdown("#### Suggested Questions")
        cols = st.columns(2)
        for idx, q in enumerate(_SUGGESTED_QUESTIONS):
            with cols[idx % 2]:
                if st.button(q, key=f"sugg_{analysis_id}_{idx}", use_container_width=True):
                    _ask_and_append(client, analysis_id, q, top_k, history)
                    st.rerun()

    # Clear conversation control
    if history:
        if st.button("Clear Conversation", key=f"clear_chat_{analysis_id}"):
            st.session_state[history_key] = []
            st.rerun()

    # Render message history
    for msg in history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("insufficient_evidence"):
                st.warning("Limited evidence in retrieved chunks — review additional files before acting.")
            sources = msg.get("sources") or []
            if sources:
                with st.expander(f"Source References ({len(sources)} retrieved chunks)"):
                    for i, src in enumerate(sources, start=1):
                        score_str = f" · similarity `{src['score']:.3f}`" if src.get("score") is not None else ""
                        sym_str = f" · `{src['symbol_name']}`" if src.get("symbol_name") else ""
                        st.markdown(
                            f"**[{i}]** `{src['file_path']}:{src['start_line']}-{src['end_line']}` "
                            f"({src.get('language', 'Text')}{sym_str}{score_str})"
                        )
                        st.code(src.get("snippet", ""), language=src.get("language", "text").lower())

    user_prompt = st.chat_input("Ask a question about this repository...")
    if user_prompt:
        _ask_and_append(client, analysis_id, user_prompt, top_k, history)
        st.rerun()


def _ask_and_append(
    client: RepoMindAPIClient,
    analysis_id: str,
    question: str,
    top_k: int,
    history: List[dict],
) -> None:
    prior_turns = [{"role": m["role"], "content": m["content"]} for m in history[-6:]]
    history.append({"role": "user", "content": question})

    with st.spinner("Retrieving relevant code chunks and generating grounded answer..."):
        try:
            resp = client.chat(
                analysis_id=analysis_id,
                question=question,
                top_k=top_k,
                chat_history=prior_turns,
            )
            history.append(
                {
                    "role": "assistant",
                    "content": resp.get("answer", ""),
                    "sources": resp.get("sources") or [],
                    "insufficient_evidence": bool(resp.get("insufficient_evidence", False)),
                }
            )
        except APIClientError as exc:
            history.append(
                {
                    "role": "assistant",
                    "content": f"Error answering question: {exc.message}",
                    "sources": [],
                    "insufficient_evidence": False,
                }
            )
