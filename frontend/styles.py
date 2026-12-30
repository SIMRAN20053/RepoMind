"""Dark SaaS developer styling for the RepoMind Streamlit interface."""

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    code, pre {
        font-family: 'JetBrains Mono', monospace !important;
    }

    .stApp {
        background: radial-gradient(circle at 12% 0%, rgba(99, 102, 241, 0.12), transparent 38%),
                    radial-gradient(circle at 88% 4%, rgba(34, 211, 238, 0.08), transparent 32%),
                    #0B0F19;
        color: #E5E7EB;
    }

    section[data-testid="stSidebar"] {
        background-color: #0E1424;
        border-right: 1px solid #1E293B;
    }

    .rm-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 4px 0 12px 0;
    }

    .rm-logo-badge {
        width: 36px;
        height: 36px;
        border-radius: 10px;
        background: linear-gradient(135deg, #6366F1, #22D3EE);
        display: flex;
        align-items: center;
        justify-content: center;
        color: white;
        font-weight: 700;
        font-size: 16px;
        box-shadow: 0 4px 16px rgba(99, 102, 241, 0.35);
    }

    .rm-brand-title {
        font-size: 18px;
        font-weight: 700;
        color: #F9FAFB;
        letter-spacing: -0.02em;
        line-height: 1.1;
    }

    .rm-brand-sub {
        font-size: 11px;
        color: #94A3B8;
        letter-spacing: 0.02em;
    }

    .rm-card {
        background: rgba(17, 24, 39, 0.85);
        border: 1px solid #1E293B;
        border-radius: 12px;
        padding: 18px 20px;
        margin-bottom: 14px;
        transition: border-color 0.2s ease, transform 0.2s ease;
    }

    .rm-card:hover {
        border-color: rgba(99, 102, 241, 0.45);
    }

    .rm-kpi-label {
        font-size: 12px;
        font-weight: 500;
        color: #94A3B8;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 6px;
    }

    .rm-kpi-value {
        font-size: 24px;
        font-weight: 700;
        color: #F8FAFC;
        letter-spacing: -0.02em;
    }

    .rm-kpi-sub {
        font-size: 12px;
        color: #64748B;
        margin-top: 4px;
    }

    .rm-hero {
        background: linear-gradient(135deg, rgba(99, 102, 241, 0.14), rgba(15, 23, 42, 0.88));
        border: 1px solid rgba(99, 102, 241, 0.28);
        border-radius: 14px;
        padding: 22px 26px;
        margin-bottom: 18px;
    }

    .rm-hero h1 {
        font-size: 28px;
        font-weight: 700;
        color: #F8FAFC;
        margin: 0 0 6px 0;
        letter-spacing: -0.02em;
    }

    .rm-hero p {
        color: #CBD5E1;
        font-size: 14px;
        margin: 0;
    }

    .rm-pill {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 500;
        margin: 2px 4px 2px 0;
        background: rgba(99, 102, 241, 0.16);
        color: #C7D2FE;
        border: 1px solid rgba(99, 102, 241, 0.35);
    }

    .rm-pill-cyan {
        background: rgba(34, 211, 238, 0.12);
        color: #67E8F9;
        border: 1px solid rgba(34, 211, 238, 0.3);
    }

    .rm-pill-high {
        background: rgba(239, 68, 68, 0.15);
        color: #FCA5A5;
        border: 1px solid rgba(239, 68, 68, 0.38);
    }

    .rm-pill-medium {
        background: rgba(245, 158, 11, 0.15);
        color: #FCD34D;
        border: 1px solid rgba(245, 158, 11, 0.38);
    }

    .rm-pill-low {
        background: rgba(34, 197, 94, 0.15);
        color: #86EFAC;
        border: 1px solid rgba(34, 197, 94, 0.38);
    }

    .rm-pill-info {
        background: rgba(56, 189, 248, 0.15);
        color: #7DD3FC;
        border: 1px solid rgba(56, 189, 248, 0.35);
    }

    .rm-status-dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        margin-right: 6px;
    }

    .rm-source-box {
        background: #0F172A;
        border: 1px solid #1E293B;
        border-left: 3px solid #6366F1;
        border-radius: 8px;
        padding: 10px 12px;
        margin: 6px 0;
        font-size: 13px;
    }

    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #6366F1, #4F46E5);
        border: none;
        border-radius: 8px;
        font-weight: 600;
        color: #FFFFFF;
        transition: opacity 0.15s ease;
    }

    .stButton > button[kind="primary"]:hover {
        opacity: 0.92;
    }

    div[data-testid="stMetric"] {
        background: rgba(17, 24, 39, 0.8);
        border: 1px solid #1E293B;
        border-radius: 10px;
        padding: 12px 14px;
    }
</style>
"""
