"""Main Dashboard view: repository ingestion, live progress, overview, analytics, and file explorer."""

from __future__ import annotations

import time
from typing import Optional

import pandas as pd
import streamlit as st

from frontend.api_client import APIClientError, RepoMindAPIClient
from frontend.components.cards import render_kpi_card, render_pills
from frontend.components.charts import (
    render_directory_stats_chart,
    render_extension_bar_chart,
    render_language_pie_chart,
)
from frontend.components.file_explorer import render_file_explorer


def render_dashboard(client: RepoMindAPIClient, active_record: Optional[dict]) -> None:
    st.markdown(
        """
        <div class="rm-hero">
            <h1>RepoMind</h1>
            <p>AI-powered GitHub repository intelligence — AST inspection, architecture analysis, grounded RAG Q&amp;A, and developer documentation.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Analyze a New GitHub Repository", expanded=active_record is None):
        with st.form("analyze_repo_form", clear_on_submit=False):
            repo_url = st.text_input(
                "GitHub Repository URL",
                placeholder="https://github.com/owner/repository",
            )
            col_tok, col_ai, col_rag = st.columns([2, 1, 1])
            with col_tok:
                github_token = st.text_input(
                    "GitHub Access Token (optional, for private repos)",
                    type="password",
                    placeholder="ghp_... or github_pat_...",
                )
            with col_ai:
                st.write("")
                run_ai = st.checkbox("AI Analysis", value=True, help="Overview, architecture & code review via Gemini")
            with col_rag:
                st.write("")
                build_rag = st.checkbox("Build RAG Index", value=True, help="Embed code chunks in ChromaDB for chat")

            submitted = st.form_submit_button("Analyze Repository", type="primary", use_container_width=True)

        if submitted:
            if not repo_url.strip():
                st.error("Please enter a GitHub repository URL.")
            else:
                try:
                    resp = client.start_analysis(
                        repo_url=repo_url.strip(),
                        github_token=github_token.strip() or None,
                        run_ai_analysis=run_ai,
                        build_rag_index=build_rag,
                    )
                    analysis_id = resp["analysis_id"]
                    st.session_state["active_analysis_id"] = analysis_id
                    _poll_until_complete(client, analysis_id)
                    st.rerun()
                except APIClientError as exc:
                    st.error(f"Analysis failed to start: {exc.message}")

    if active_record is None:
        st.markdown(
            """
            <div class="rm-card">
                <h4 style="margin-top:0;color:#F8FAFC;">Ready to explore a codebase</h4>
                <p style="color:#94A3B8;margin-bottom:0;">
                    Submit any public GitHub URL (or a private repository URL with a personal access token) above.
                    RepoMind will safely clone, filter, analyze, chunk, embed, and generate grounded architectural insights.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    _render_active_overview(client, active_record)


def _poll_until_complete(client: RepoMindAPIClient, analysis_id: str) -> None:
    progress_bar = st.progress(5, text="Starting repository analysis...")
    status_box = st.empty()
    max_polls = 240  # ~4 minutes max UI poll

    for _ in range(max_polls):
        try:
            st_data = client.get_status(analysis_id)
        except APIClientError as exc:
            status_box.error(f"Error checking status: {exc.message}")
            return

        pct = int(st_data.get("progress_percent", 0))
        step = st_data.get("current_step", "Processing...")
        status = st_data.get("status", "pending")
        progress_bar.progress(min(100, max(0, pct)), text=f"{step} ({pct}%)")

        if status == "completed":
            status_box.success(f"Analysis complete for **{st_data.get('repo_name')}**!")
            for w in st_data.get("warnings") or []:
                st.warning(w)
            time.sleep(0.5)
            return
        if status == "failed":
            status_box.error(f"Analysis failed: {st_data.get('error_message') or 'Unknown error'}")
            return
        time.sleep(1.0)

    status_box.warning("Analysis is still running in the background. Check Recent Analyses shortly.")


def _render_active_overview(client: RepoMindAPIClient, record: dict) -> None:
    meta = record.get("metadata") or {}
    analysis = record.get("analysis") or {}
    stats = analysis.get("stats") or {}
    overview = record.get("overview") or {}

    status = record.get("status", "unknown")
    st.markdown(f"### {meta.get('full_name', 'Repository')}")
    sub_parts = [f"[{meta.get('repo_url')}]({meta.get('repo_url')})"]
    if meta.get("default_branch"):
        sub_parts.append(f"Branch: `{meta['default_branch']}`")
    if meta.get("stars") is not None:
        sub_parts.append(f"Stars: {meta['stars']:,}")
    if meta.get("license_name"):
        sub_parts.append(f"License: `{meta['license_name']}`")
    sub_parts.append(f"Status: `{status}`")
    st.caption(" · ".join(sub_parts))

    if record.get("error_message"):
        st.error(record["error_message"])
    for warning in record.get("warnings") or []:
        st.warning(warning)

    if meta.get("description"):
        st.markdown(f"> {meta['description']}")

    # KPI Row
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Primary Language", stats.get("primary_language", "Unknown"), f"{len(stats.get('language_breakdown') or {})} languages detected")
    with c2:
        render_kpi_card("Files Analyzed", f"{stats.get('total_files_analyzed', 0):,}", f"{stats.get('skipped_files', 0):,} skipped / {stats.get('total_files_scanned', 0):,} scanned")
    with c3:
        render_kpi_card("Lines of Code", f"{stats.get('total_lines', 0):,}", f"{(stats.get('total_bytes', 0) / 1024):.1f} KB text")
    with c4:
        render_kpi_card("Chunks Indexed", f"{stats.get('chunks_indexed', 0):,}", f"Duration: {stats.get('analysis_duration_seconds', 0):.2f}s")

    # Tabs
    tab_ov, tab_charts, tab_meta, tab_files = st.tabs(
        ["Overview & Insights", "Analytics Dashboard", "Dependencies & APIs", "File Explorer"]
    )

    with tab_ov:
        if overview:
            st.markdown("#### AI Repository Summary")
            st.markdown(overview.get("summary") or overview.get("raw_markdown") or "_No summary returned._")
            if overview.get("purpose"):
                st.markdown(f"**Purpose:** {overview['purpose']}")
            if overview.get("readme_summary"):
                st.markdown("#### README Summary")
                st.info(overview["readme_summary"])

            col_l, col_r = st.columns(2)
            with col_l:
                if overview.get("key_components"):
                    st.markdown("#### Key Components")
                    for item in overview["key_components"]:
                        st.markdown(f"- {item}")
                if overview.get("verified_facts"):
                    st.markdown("#### Verified Facts")
                    for item in overview["verified_facts"]:
                        st.markdown(f"- {item}")
            with col_r:
                if overview.get("assumptions_and_gaps"):
                    st.markdown("#### Gaps & Uncertainties")
                    for item in overview["assumptions_and_gaps"]:
                        st.markdown(f"- {item}")
                if overview.get("recommendations"):
                    st.markdown("#### Recommendations")
                    for item in overview["recommendations"]:
                        st.markdown(f"- {item}")
        else:
            st.info(
                "AI overview was not generated for this analysis. "
                "Verify `GEMINI_API_KEY` is configured and enable AI Analysis when submitting."
            )
            if analysis.get("readme_excerpt"):
                st.markdown("#### README Excerpt")
                st.markdown(analysis["readme_excerpt"])

        st.markdown("#### Frameworks & Libraries Detected")
        frameworks = analysis.get("frameworks_detected") or []
        if frameworks:
            render_pills(frameworks, variant="cyan")
        else:
            st.caption("No known frameworks detected from manifests or imports.")

        st.markdown("#### Entry Points")
        entries = analysis.get("entry_points") or []
        if entries:
            render_pills(entries, variant="indigo")
        else:
            st.caption("No standard entry-point files detected.")

    with tab_charts:
        ch1, ch2 = st.columns(2)
        with ch1:
            render_language_pie_chart(stats.get("language_breakdown") or {})
        with ch2:
            render_extension_bar_chart(stats.get("extension_breakdown") or {})

        render_directory_stats_chart(stats.get("directory_stats") or [])

        dir_stats = stats.get("directory_stats") or []
        if dir_stats:
            st.markdown("#### Directory Breakdown")
            st.dataframe(pd.DataFrame(dir_stats), use_container_width=True, hide_index=True)

    with tab_meta:
        deps = analysis.get("dependencies") or []
        endpoints = analysis.get("api_endpoints") or []
        symbols = analysis.get("python_symbols") or []

        st.markdown(f"#### Detected Dependencies ({len(deps)})")
        if deps:
            st.dataframe(pd.DataFrame(deps), use_container_width=True, hide_index=True)
        else:
            st.caption("No dependency manifests parsed.")

        st.markdown(f"#### Detected API Endpoints ({len(endpoints)})")
        if endpoints:
            st.dataframe(pd.DataFrame(endpoints), use_container_width=True, hide_index=True)
        else:
            st.caption("No API routes detected in analyzed Python/JS/TS files.")

        st.markdown(f"#### Python AST Symbols ({len(symbols)})")
        if symbols:
            df_sym = pd.DataFrame(symbols)
            st.dataframe(df_sym, use_container_width=True, hide_index=True)
        else:
            st.caption("No Python classes or functions extracted.")

    with tab_files:
        render_file_explorer(client, record)
