"""Reusable KPI cards and badge helpers."""

from __future__ import annotations

import html
from typing import Iterable

import streamlit as st


def render_kpi_card(label: str, value: str, subtitle: str = "") -> None:
    safe_label = html.escape(str(label))
    safe_val = html.escape(str(value))
    safe_sub = html.escape(str(subtitle))
    sub_html = f'<div class="rm-kpi-sub">{safe_sub}</div>' if safe_sub else ""
    st.markdown(
        f"""
        <div class="rm-card">
            <div class="rm-kpi-label">{safe_label}</div>
            <div class="rm-kpi-value">{safe_val}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_pills(items: Iterable[str], variant: str = "indigo") -> None:
    cls = "rm-pill rm-pill-cyan" if variant == "cyan" else "rm-pill"
    pills = " ".join(f'<span class="{cls}">{html.escape(str(i))}</span>' for i in items if i)
    if pills:
        st.markdown(pills, unsafe_allow_html=True)


def severity_badge_html(severity: str) -> str:
    sev = severity.lower()
    cls = {
        "high": "rm-pill rm-pill-high",
        "medium": "rm-pill rm-pill-medium",
        "low": "rm-pill rm-pill-low",
    }.get(sev, "rm-pill rm-pill-info")
    return f'<span class="{cls}">{html.escape(sev.upper())}</span>'
