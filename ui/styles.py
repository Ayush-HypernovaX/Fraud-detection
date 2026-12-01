"""
UI styles and theming helper functions.

Reads: Theme colors and configuration from config.py.
Returns: Custom CSS injection strings and style constants.
"""

import config


def get_severity_color(severity: str) -> str:
    """Return the hex color code for a severity band."""
    return config.SEVERITY_COLORS.get(severity.upper(), config.THEME_COLORS["muted"])


def get_custom_css() -> str:
    """Return custom CSS to inject into Streamlit for a polished, executive UI."""
    return f"""
    <style>
    /* ── Layout & typography ── */
    html, body, [class*="st-"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    }}
    .main .block-container {{
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1400px;
    }}
    h1 {{
        letter-spacing: -0.02em;
        font-weight: 800 !important;
        color: {config.THEME_COLORS["text"]};
    }}

    /* ── Branded sidebar header ── */
    .sidebar-brand {{
        background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%);
        color: #FFFFFF;
        padding: 14px 16px;
        border-radius: 10px;
        margin-bottom: 14px;
        box-shadow: 0 2px 8px rgba(30, 58, 138, 0.18);
    }}
    .sidebar-brand-title {{
        font-size: 1.12rem;
        font-weight: 800;
        letter-spacing: -0.01em;
    }}
    .sidebar-brand-sub {{
        font-size: 0.76rem;
        color: #DBEAFE;
        margin-top: 2px;
    }}
    .sidebar-run-pill {{
        display: inline-block;
        margin-top: 8px;
        background: rgba(255, 255, 255, 0.15);
        color: #ECFDF5;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.7rem;
        font-weight: 600;
        font-family: monospace;
    }}

    /* ── Metric cards ── */
    div[data-testid="stMetric"] {{
        background: linear-gradient(135deg, #FFFFFF 0%, #F8FAFC 100%);
        border: 1px solid {config.THEME_COLORS["border"]};
        padding: 16px 20px;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.05);
        transition: box-shadow 0.2s ease, transform 0.15s ease;
    }}
    div[data-testid="stMetric"]:hover {{
        box-shadow: 0 4px 12px rgba(0,0,0,0.08);
        transform: translateY(-1px);
    }}
    div[data-testid="stMetric"] label {{
        color: {config.THEME_COLORS["muted"]};
        font-weight: 600;
        font-size: 0.76rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {{
        font-weight: 700;
        font-variant-numeric: tabular-nums;
        color: {config.THEME_COLORS["text"]};
    }}

    /* ── KPI accent strip cards ── */
    .kpi-card {{
        background: #FFFFFF;
        border: 1px solid {config.THEME_COLORS["border"]};
        border-radius: 10px;
        padding: 16px 18px 16px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        position: relative;
        overflow: hidden;
        transition: box-shadow 0.2s ease, transform 0.15s ease;
    }}
    .kpi-card:hover {{
        box-shadow: 0 6px 16px rgba(15,23,42,0.08);
        transform: translateY(-1px);
    }}
    .kpi-card::before {{
        content: '';
        position: absolute;
        top: 0; left: 0;
        width: 4px; height: 100%;
        border-radius: 10px 0 0 10px;
    }}
    .kpi-card.accent-blue::before {{ background: {config.THEME_COLORS["secondary"]}; }}
    .kpi-card.accent-green::before {{ background: {config.THEME_COLORS["success"]}; }}
    .kpi-card.accent-red::before {{ background: {config.THEME_COLORS["danger"]}; }}
    .kpi-card.accent-amber::before {{ background: {config.THEME_COLORS["warning"]}; }}
    .kpi-card .kpi-label {{
        color: {config.THEME_COLORS["muted"]};
        font-weight: 700;
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 6px;
    }}
    .kpi-card .kpi-value {{
        color: {config.THEME_COLORS["text"]};
        font-weight: 800;
        font-size: 1.48rem;
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
    }}
    .kpi-card .kpi-sub {{
        color: {config.THEME_COLORS["muted"]};
        font-size: 0.76rem;
        margin-top: 5px;
    }}

    /* ── Filter chips ── */
    .filter-strip {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
        padding: 6px 0 4px 0;
    }}
    .filter-chip {{
        display: inline-flex;
        align-items: center;
        background: #EFF6FF;
        color: #1E40AF;
        border: 1px solid #BFDBFE;
        border-radius: 16px;
        padding: 2px 10px;
        font-size: 0.75rem;
        font-weight: 600;
    }}

    /* ── Severity badge pill ── */
    .severity-badge {{
        display: inline-block;
        padding: 3px 10px;
        border-radius: 20px;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        line-height: 1.6;
    }}

    /* ── Progress bar ── */
    .progress-track {{
        background: {config.THEME_COLORS["border"]};
        border-radius: 6px;
        height: 8px;
        width: 100%;
        overflow: hidden;
    }}
    .progress-fill {{
        height: 100%;
        border-radius: 6px;
        transition: width 0.4s ease;
    }}

    /* ── Evidence finding card ── */
    .finding-card {{
        background: #FFFFFF;
        border: 1px solid {config.THEME_COLORS["border"]};
        border-radius: 8px;
        padding: 16px 20px;
        margin-bottom: 10px;
        transition: box-shadow 0.15s ease;
    }}
    .finding-card:hover {{
        box-shadow: 0 3px 10px rgba(15,23,42,0.06);
    }}
    .finding-card .rule-header {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
        gap: 8px;
        flex-wrap: wrap;
    }}
    .finding-card .rule-name {{
        font-weight: 700;
        font-size: 0.95rem;
        color: {config.THEME_COLORS["text"]};
    }}
    .finding-card .rule-points {{
        font-weight: 700;
        font-size: 0.8rem;
        padding: 2px 10px;
        border-radius: 20px;
    }}
    .finding-card .rule-explanation {{
        color: #334155;
        font-size: 0.9rem;
        margin: 6px 0;
        line-height: 1.55;
    }}
    .finding-card .rule-evidence {{
        color: {config.THEME_COLORS["muted"]};
        font-size: 0.78rem;
        word-break: break-word;
    }}

    /* ── Status match/mismatch labels ── */
    .status-match {{
        color: #16A34A;
        font-weight: 700;
        font-size: 0.9rem;
    }}
    .status-mismatch {{
        color: #DC2626;
        font-weight: 700;
        font-size: 0.9rem;
    }}

    /* ── Tabs & sidebar polish ── */
    button[data-baseweb="tab"] {{
        font-weight: 600;
        font-size: 0.88rem;
    }}
    section[data-testid="stSidebar"] {{
        background: linear-gradient(180deg, #F8FAFC 0%, #F1F5F9 100%);
    }}
    div[data-testid="stDataFrame"] {{
        border: 1px solid {config.THEME_COLORS["border"]};
        border-radius: 8px;
        overflow: hidden;
    }}
    </style>
    """
