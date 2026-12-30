"""Interactive repository directory tree and redacted source code viewer."""

from __future__ import annotations

import streamlit as st

from frontend.api_client import APIClientError, RepoMindAPIClient

_LANG_SYNTAX = {
    "Python": "python",
    "JavaScript": "javascript",
    "TypeScript": "typescript",
    "JSON": "json",
    "YAML": "yaml",
    "TOML": "toml",
    "HTML": "html",
    "CSS": "css",
    "SCSS": "scss",
    "SQL": "sql",
    "Shell": "bash",
    "PowerShell": "powershell",
    "Markdown": "markdown",
    "Go": "go",
    "Rust": "rust",
    "Java": "java",
    "C": "c",
    "C++": "cpp",
    "C#": "csharp",
    "Ruby": "ruby",
    "PHP": "php",
    "Dockerfile": "dockerfile",
    "XML": "xml",
}


def render_file_explorer(client: RepoMindAPIClient, record: dict) -> None:
    analysis = record.get("analysis") or {}
    tree = analysis.get("directory_tree", "")
    file_paths = analysis.get("file_paths") or []
    analysis_id = record["analysis_id"]

    col_tree, col_viewer = st.columns([1, 2], gap="medium")

    with col_tree:
        st.markdown("#### Directory Tree")
        st.code(tree or "(empty)", language="text")

    with col_viewer:
        st.markdown("#### Source Preview")
        if not file_paths:
            st.info("No extracted files to preview.")
            return

        filter_text = st.text_input(
            "Filter files",
            placeholder="e.g. main.py, api/, config",
            key=f"explorer_filter_{analysis_id}",
        )
        filtered = (
            [p for p in file_paths if filter_text.lower() in p.lower()]
            if filter_text.strip()
            else file_paths
        )
        if not filtered:
            st.warning("No files match that filter.")
            return

        selected = st.selectbox(
            "Select a file to inspect",
            options=filtered,
            key=f"explorer_select_{analysis_id}",
        )
        if selected:
            try:
                file_data = client.get_file_content(analysis_id, selected)
                lang = file_data.get("language", "Text")
                line_count = file_data.get("line_count", 0)
                size_kb = (file_data.get("size_bytes", 0) or 0) / 1024.0
                st.caption(f"`{selected}` · {lang} · {line_count} lines · {size_kb:.1f} KB (secrets auto-redacted)")
                content = file_data.get("content", "")
                st.code(
                    content[:20000] + ("\n\n... (preview truncated at 20,000 chars)" if len(content) > 20000 else ""),
                    language=_LANG_SYNTAX.get(lang, "text"),
                    line_numbers=True,
                )
            except APIClientError as exc:
                st.error(f"Could not load file preview: {exc.message}")
