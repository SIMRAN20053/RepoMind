"""Architecture Analysis view with structured sections and Mermaid diagram rendering."""

from __future__ import annotations

import html
from typing import Optional

import streamlit as st
import streamlit.components.v1 as components


def render_architecture(active_record: Optional[dict]) -> None:
    st.markdown("## Architecture Analysis")
    if active_record is None:
        st.info("Analyze or select a repository first to view its architecture.")
        return

    meta = active_record.get("metadata") or {}
    st.caption(f"Repository: **{meta.get('full_name')}**")

    arch = active_record.get("architecture")
    if not arch:
        st.warning(
            "AI architecture analysis is not available for this run. "
            "Ensure `GEMINI_API_KEY` is configured and re-analyze with AI Analysis enabled."
        )
        analysis = active_record.get("analysis") or {}
        if analysis.get("directory_tree"):
            st.markdown("#### Detected Directory Structure")
            st.code(analysis["directory_tree"], language="text")
        return

    st.markdown("#### Architectural Overview")
    st.markdown(arch.get("overview") or arch.get("raw_markdown") or "_Not available._")

    if arch.get("project_purpose"):
        st.markdown(f"**Project Purpose:** {arch['project_purpose']}")

    # Structured Layer Cards
    c1, c2 = st.columns(2)
    with c1:
        _layer_card("Frontend / Backend Separation", arch.get("frontend_backend_separation"))
        _layer_card("Database & Persistence", arch.get("database_integrations"))
    with c2:
        _layer_card("API Communication Flow", arch.get("api_communication_flow"))
        _layer_card("External Service Integrations", arch.get("external_services"))

    # Mermaid Diagram
    mermaid_code = (arch.get("mermaid_diagram") or "").strip()
    if mermaid_code:
        st.markdown("#### Architecture Diagram")
        _render_mermaid(mermaid_code)
        with st.expander("View Mermaid source"):
            st.code(mermaid_code, language="mermaid")

    # Major Components
    components_list = arch.get("major_components") or []
    if components_list:
        st.markdown("#### Major Components")
        for comp in components_list:
            name = html.escape(str(comp.get("name", "Component")))
            path = html.escape(str(comp.get("path", "")))
            resp = html.escape(str(comp.get("responsibility", "")))
            st.markdown(
                f"""
                <div class="rm-card">
                    <div style="font-weight:600;color:#F8FAFC;">{name}
                        <span class="rm-pill" style="margin-left:8px;">{path}</span>
                    </div>
                    <div style="color:#CBD5E1;font-size:13.5px;margin-top:6px;">{resp}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Weaknesses & Recommendations
    w_col, r_col = st.columns(2)
    with w_col:
        st.markdown("#### Potential Design Weaknesses")
        weaknesses = arch.get("weaknesses") or []
        if weaknesses:
            for w in weaknesses:
                st.markdown(f"- {w}")
        else:
            st.caption("None identified.")
    with r_col:
        st.markdown("#### Recommendations")
        recs = arch.get("recommendations") or []
        if recs:
            for r in recs:
                st.markdown(f"- {r}")
        else:
            st.caption("None identified.")


def _layer_card(title: str, body: Optional[str]) -> None:
    safe_title = html.escape(title)
    safe_body = html.escape(body or "Not detected in analyzed files.")
    st.markdown(
        f"""
        <div class="rm-card">
            <div class="rm-kpi-label">{safe_title}</div>
            <div style="color:#E2E8F0;font-size:13.5px;line-height:1.5;">{safe_body}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_mermaid(code: str) -> None:
    escaped = html.escape(code)
    mermaid_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
        <style>
            body {{
                margin: 0;
                padding: 16px;
                background: #0F172A;
                color: #E2E8F0;
                font-family: Inter, sans-serif;
                display: flex;
                justify-content: center;
                overflow-x: auto;
            }}
            .mermaid svg {{
                max-width: 100%;
                height: auto;
            }}
        </style>
    </head>
    <body>
        <pre class="mermaid">{escaped}</pre>
        <script>
            mermaid.initialize({{
                startOnLoad: true,
                theme: 'dark',
                securityLevel: 'strict'
            }});
        </script>
    </body>
    </html>
    """
    components.html(mermaid_html, height=440, scrolling=True)
