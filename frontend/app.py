"""RepoMind – GenAI GitHub Repository Analyzer Streamlit Application."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure repository root is on sys.path when launched via `streamlit run frontend/app.py`
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st
from dotenv import load_dotenv

from frontend.api_client import APIClientError, RepoMindAPIClient
from frontend.styles import CUSTOM_CSS
from frontend.views.architecture import render_architecture
from frontend.views.chat import render_chat
from frontend.views.code_review import render_code_review
from frontend.views.dashboard import render_dashboard
from frontend.views.documentation import render_documentation
from frontend.views.history import render_history
from frontend.views.settings import render_settings

load_dotenv()

st.set_page_config(
    page_title="RepoMind – GitHub Repository Analyzer",
    page_icon="RM",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

_PAGES = [
    "Dashboard",
    "Architecture",
    "Repository Chat",
    "Code Review",
    "Documentation",
    "Recent Analyses",
    "Settings",
]


def _render_sidebar(client: RepoMindAPIClient) -> str:
    with st.sidebar:
        st.markdown(
            """
            <div class="rm-brand">
                <div class="rm-logo-badge">RM</div>
                <div>
                    <div class="rm-brand-title">RepoMind</div>
                    <div class="rm-brand-sub">GitHub Repo Intelligence</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Navigation
        default_page = st.session_state.get("nav_page", "Dashboard")
        default_idx = _PAGES.index(default_page) if default_page in _PAGES else 0
        page = st.radio(
            "Navigation",
            options=_PAGES,
            index=default_idx,
            label_visibility="collapsed",
        )
        st.session_state["nav_page"] = page

        st.divider()

        # Active repository selector
        summaries = []
        backend_online = False
        gemini_ready = False
        try:
            cfg = client.get_config_status()
            backend_online = True
            gemini_ready = bool(cfg.get("gemini_configured"))
            summaries = client.list_analyses()
        except APIClientError:
            backend_online = False

        if summaries:
            options = {s["analysis_id"]: f"{s['full_name']} ({s['primary_language']})" for s in summaries}
            ids = list(options.keys())
            current_id = st.session_state.get("active_analysis_id")
            if current_id not in options:
                current_id = ids[0]
                st.session_state["active_analysis_id"] = current_id

            selected_id = st.selectbox(
                "Active Repository",
                options=ids,
                index=ids.index(current_id),
                format_func=lambda x: options[x],
            )
            st.session_state["active_analysis_id"] = selected_id
        else:
            st.caption("No analyzed repositories yet.")

        st.divider()

        # Status indicators
        api_color = "#22C55E" if backend_online else "#EF4444"
        ai_color = "#22C55E" if gemini_ready else "#F59E0B"
        api_label = "Backend Online" if backend_online else "Backend Offline"
        ai_label = "Gemini Configured" if gemini_ready else "Gemini Key Missing"
        st.markdown(
            f"""
            <div style="font-size:12px;color:#94A3B8;line-height:1.9;">
                <div><span class="rm-status-dot" style="background:{api_color};"></span>{api_label}</div>
                <div><span class="rm-status-dot" style="background:{ai_color};"></span>{ai_label}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return page


def main() -> None:
    client = RepoMindAPIClient()
    page = _render_sidebar(client)

    active_record = None
    active_id = st.session_state.get("active_analysis_id")
    if active_id:
        try:
            active_record = client.get_analysis(active_id)
        except APIClientError:
            active_record = None
            st.session_state["active_analysis_id"] = None

    if page == "Dashboard":
        render_dashboard(client, active_record)
    elif page == "Architecture":
        render_architecture(active_record)
    elif page == "Repository Chat":
        render_chat(client, active_record)
    elif page == "Code Review":
        render_code_review(active_record)
    elif page == "Documentation":
        render_documentation(client, active_record)
    elif page == "Recent Analyses":
        render_history(client)
    elif page == "Settings":
        render_settings(client)


if __name__ == "__main__":
    main()
