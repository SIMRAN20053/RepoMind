"""Recent Analyses history view."""

from __future__ import annotations

import streamlit as st

from frontend.api_client import APIClientError, RepoMindAPIClient


def render_history(client: RepoMindAPIClient) -> None:
    st.markdown("## Recent Analyses")
    try:
        items = client.list_analyses()
    except APIClientError as exc:
        st.error(exc.message)
        return

    if not items:
        st.info("No repositories have been analyzed yet. Start from the Dashboard!")
        return

    for item in items:
        aid = item["analysis_id"]
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([3, 2, 1, 1])
            with c1:
                st.markdown(f"**{item['full_name']}**")
                st.caption(
                    f"`{item['primary_language']}` · {item['total_files_analyzed']} files · "
                    f"{item['chunks_indexed']} chunks · status: `{item['status']}`"
                )
            with c2:
                st.caption(f"ID: `{aid}`")
                st.caption(f"At: {item['analyzed_at'][:19].replace('T', ' ')} UTC")
            with c3:
                if st.button("Open", key=f"open_{aid}", use_container_width=True, type="primary"):
                    st.session_state["active_analysis_id"] = aid
                    st.session_state["nav_page"] = "Dashboard"
                    st.rerun()
            with c4:
                if st.button("Delete", key=f"del_{aid}", use_container_width=True):
                    try:
                        client.delete_analysis(aid)
                        if st.session_state.get("active_analysis_id") == aid:
                            st.session_state["active_analysis_id"] = None
                        st.success(f"Deleted {item['full_name']}.")
                        st.rerun()
                    except APIClientError as exc:
                        st.error(exc.message)
