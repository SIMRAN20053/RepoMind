"""Plotly visualizations built strictly from real repository analytics."""

from __future__ import annotations

from typing import Dict, List

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

_PALETTE = [
    "#6366F1", "#22D3EE", "#34D399", "#F59E0B", "#EC4899",
    "#A78BFA", "#38BDF8", "#FB7185", "#4ADE80", "#FACC15",
]

_BASE_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#CBD5E1", family="Inter, sans-serif", size=12),
    margin=dict(t=36, b=24, l=16, r=16),
)


def render_language_pie_chart(language_breakdown: Dict[str, int]) -> None:
    if not language_breakdown:
        st.info("No language data available.")
        return

    labels = list(language_breakdown.keys())[:10]
    values = [language_breakdown[k] for k in labels]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.52,
                marker=dict(colors=_PALETTE[: len(labels)], line=dict(color="#0B0F19", width=2)),
                textinfo="label+percent",
                hovertemplate="<b>%{label}</b><br>Files: %{value}<br>Share: %{percent}<extra></extra>",
            )
        ]
    )
    fig.update_layout(
        title=dict(text="Language Distribution (by file count)", font=dict(color="#F1F5F9", size=14)),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
        height=340,
        **_BASE_LAYOUT,
    )
    st.plotly_chart(fig, use_container_width=True)


def render_extension_bar_chart(extension_breakdown: Dict[str, int]) -> None:
    if not extension_breakdown:
        st.info("No file extension data available.")
        return

    top_items = list(extension_breakdown.items())[:12]
    exts = [k for k, _ in top_items]
    counts = [v for _, v in top_items]
    fig = px.bar(
        x=exts,
        y=counts,
        labels={"x": "Extension", "y": "Files"},
        color=counts,
        color_continuous_scale=["#312E81", "#6366F1", "#22D3EE"],
    )
    fig.update_layout(
        title=dict(text="File Counts by Extension", font=dict(color="#F1F5F9", size=14)),
        coloraxis_showscale=False,
        height=340,
        xaxis=dict(gridcolor="#1E293B"),
        yaxis=dict(gridcolor="#1E293B"),
        **_BASE_LAYOUT,
    )
    st.plotly_chart(fig, use_container_width=True)


def render_directory_stats_chart(directory_stats: List[Dict]) -> None:
    if not directory_stats:
        st.info("No directory statistics available.")
        return

    top_dirs = directory_stats[:12]
    dirs = [d["directory"] for d in top_dirs][::-1]
    lines = [d["total_lines"] for d in top_dirs][::-1]
    files = [d["file_count"] for d in top_dirs][::-1]

    fig = go.Figure(
        data=[
            go.Bar(
                y=dirs,
                x=lines,
                orientation="h",
                marker=dict(color="#6366F1"),
                customdata=files,
                hovertemplate="<b>%{y}</b><br>Lines: %{x:,}<br>Files: %{customdata}<extra></extra>",
            )
        ]
    )
    fig.update_layout(
        title=dict(text="Lines of Code by Top-Level Directory", font=dict(color="#F1F5F9", size=14)),
        height=max(280, len(dirs) * 28 + 80),
        xaxis=dict(title="Lines", gridcolor="#1E293B"),
        yaxis=dict(gridcolor="#1E293B"),
        **_BASE_LAYOUT,
    )
    st.plotly_chart(fig, use_container_width=True)
