"""Code Quality and Security preliminary review view."""

from __future__ import annotations

import html
from typing import Optional

import streamlit as st

from frontend.components.cards import render_kpi_card, severity_badge_html


def render_code_review(active_record: Optional[dict]) -> None:
    st.markdown("## Code Quality & Security Review")
    if active_record is None:
        st.info("Analyze or select a repository first to inspect review observations.")
        return

    meta = active_record.get("metadata") or {}
    st.caption(f"Repository: **{meta.get('full_name')}**")

    review = active_record.get("code_review")
    secret_warnings = (active_record.get("analysis") or {}).get("secret_warnings") or []

    st.info(
        "**Disclaimer:** This is a preliminary AI-assisted review and pattern scan. "
        "It is NOT a substitute for comprehensive static analysis, dynamic testing, or formal security auditing. "
        "Any detected secret-like strings are automatically redacted as `[REDACTED]`."
    )

    if not review and not secret_warnings:
        st.warning(
            "AI code review was not generated for this run. "
            "Ensure `GEMINI_API_KEY` is set and re-analyze with AI Analysis enabled."
        )
        return

    issues = (review or {}).get("issues") or []
    counts = {"high": 0, "medium": 0, "low": 0, "info": 0}
    for issue in issues:
        sev = str(issue.get("severity", "info")).lower()
        if sev in counts:
            counts[sev] += 1

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("High Severity", str(counts["high"]))
    with c2:
        render_kpi_card("Medium Severity", str(counts["medium"]))
    with c3:
        render_kpi_card("Low Severity", str(counts["low"]))
    with c4:
        render_kpi_card("Informational", str(counts["info"]))

    if review and review.get("summary"):
        st.markdown("#### Executive Summary")
        st.markdown(review["summary"])

    if not issues:
        st.success("No issues reported in the preliminary review.")
        return

    # Filters
    f1, f2 = st.columns(2)
    with f1:
        selected_sevs = st.multiselect(
            "Filter by severity",
            options=["high", "medium", "low", "info"],
            default=["high", "medium", "low", "info"],
        )
    with f2:
        categories = sorted({str(i.get("category", "maintainability")) for i in issues})
        selected_cats = st.multiselect(
            "Filter by category",
            options=categories,
            default=categories,
        )

    filtered = [
        i
        for i in issues
        if str(i.get("severity", "info")).lower() in selected_sevs
        and str(i.get("category", "maintainability")) in selected_cats
    ]

    st.markdown(f"#### Observations ({len(filtered)})")
    for issue in filtered:
        badge = severity_badge_html(str(issue.get("severity", "info")))
        title = html.escape(str(issue.get("title", "Observation")))
        cat = html.escape(str(issue.get("category", "maintainability")))
        conf = html.escape(str(issue.get("confidence", "medium")))
        loc = html.escape(str(issue.get("file_path", "unknown")))
        line_ref = issue.get("line_reference")
        if line_ref:
            loc += f" ({html.escape(str(line_ref))})"
        explanation = html.escape(str(issue.get("explanation", "")))
        impact = html.escape(str(issue.get("impact", "")))
        remediation = html.escape(str(issue.get("remediation", "")))

        st.markdown(
            f"""
            <div class="rm-card">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    {badge}
                    <span style="font-weight:600;color:#F8FAFC;font-size:15px;">{title}</span>
                </div>
                <div style="color:#94A3B8;font-size:12px;margin-top:6px;">
                    Location: <code>{loc}</code> · Category: <b>{cat}</b> · Confidence: <b>{conf}</b>
                </div>
                <div style="color:#E2E8F0;font-size:13.5px;margin-top:10px;">
                    <b>Explanation:</b> {explanation}
                </div>
                <div style="color:#CBD5E1;font-size:13px;margin-top:6px;">
                    <b>Impact:</b> {impact}
                </div>
                <div style="color:#A5F3FC;font-size:13px;margin-top:6px;">
                    <b>Remediation:</b> {remediation}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
