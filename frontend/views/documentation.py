"""Documentation Generator & Report Export view."""

from __future__ import annotations

from typing import Optional

import streamlit as st

from frontend.api_client import APIClientError, RepoMindAPIClient

_DOC_TABS = [
    ("readme_draft", "README Draft"),
    ("architecture_doc", "Architecture Doc"),
    ("module_explanations", "Module Explanations"),
    ("api_documentation", "API Documentation"),
    ("onboarding_guide", "Onboarding Guide"),
]


def render_documentation(client: RepoMindAPIClient, active_record: Optional[dict]) -> None:
    st.markdown("## Documentation Generator & Export")
    if active_record is None:
        st.info("Analyze or select a repository first to generate documentation.")
        return

    analysis_id = active_record["analysis_id"]
    repo_name = (active_record.get("metadata") or {}).get("name", "repository")
    st.caption(f"Repository: **{(active_record.get('metadata') or {}).get('full_name')}**")

    # Full report export buttons
    st.markdown("#### Export Full Analysis Report")
    exp_col1, exp_col2 = st.columns(2)
    with exp_col1:
        if st.button("Prepare Markdown Report", use_container_width=True):
            try:
                md = client.get_report(analysis_id, fmt="markdown")
                st.session_state[f"report_md_{analysis_id}"] = md
            except APIClientError as exc:
                st.error(exc.message)
        if f"report_md_{analysis_id}" in st.session_state:
            st.download_button(
                label="Download Markdown Report",
                data=st.session_state[f"report_md_{analysis_id}"],
                file_name=f"{repo_name}_repomind_report.md",
                mime="text/markdown",
                use_container_width=True,
            )

    with exp_col2:
        if st.button("Prepare JSON Report", use_container_width=True):
            try:
                js = client.get_report(analysis_id, fmt="json")
                st.session_state[f"report_json_{analysis_id}"] = js
            except APIClientError as exc:
                st.error(exc.message)
        if f"report_json_{analysis_id}" in st.session_state:
            st.download_button(
                label="Download JSON Report",
                data=st.session_state[f"report_json_{analysis_id}"],
                file_name=f"{repo_name}_repomind_report.json",
                mime="application/json",
                use_container_width=True,
            )

    st.divider()
    st.markdown("#### AI-Generated Technical Documentation")

    gen_col1, gen_col2 = st.columns([2, 1])
    with gen_col1:
        doc_choice = st.selectbox(
            "Select documentation to generate",
            options=["all"] + [k for k, _ in _DOC_TABS],
            format_func=lambda x: "Generate Complete Documentation Suite (All)" if x == "all" else dict(_DOC_TABS).get(x, x),
        )
    with gen_col2:
        st.write("")
        st.write("")
        gen_clicked = st.button("Generate Documentation", type="primary", use_container_width=True)

    if gen_clicked:
        with st.spinner("Generating grounded documentation using Gemini..."):
            try:
                bundle = client.generate_documentation(analysis_id, doc_type=doc_choice)
                active_record["documentation"] = bundle
                st.success("Documentation generated successfully!")
                st.rerun()
            except APIClientError as exc:
                st.error(f"Documentation generation failed: {exc.message}")

    docs = active_record.get("documentation") or {}
    if not any(docs.get(k) for k, _ in _DOC_TABS):
        st.info("No generated documentation yet. Click **Generate Documentation** above.")
        return

    tabs = st.tabs([label for _, label in _DOC_TABS])
    for tab, (key, label) in zip(tabs, _DOC_TABS):
        with tab:
            content = docs.get(key) or ""
            if not content:
                st.caption(f"{label} has not been generated yet.")
                continue
            st.download_button(
                label=f"Download {label} (.md)",
                data=content,
                file_name=f"{repo_name}_{key}.md",
                mime="text/markdown",
                key=f"dl_{analysis_id}_{key}",
            )
            st.markdown(content)
