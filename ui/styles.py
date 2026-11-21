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
    """Return custom CSS to inject into Streamlit for a polished, modern UI."""
    return f"""
    <style>
    /* ── Global typography ── */
    html, body, [class*="st-"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    }}

    /* ── Metric cards ── */
    div[data-testid="stMetric"] {{
        background: linear-gradient(135deg, #FFFFFF 0%, #F8FAFC 100%);
        border: 1px solid {config.THEME_COLORS["border"]};
        padding: 16px 20px;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.06);
        transition: box-shadow 0.2s ease, transform 0.15s ease;
    }}
    div[data-testid="stMetric"]:hover {{
        box-shadow: 0 4px 12px rgba(0,0,0,0.08);
        transform: translateY(-1px);
    }}
    div[data-testid="stMetric"] label {{
        color: {config.THEME_COLORS["muted"]};
        font-weight: 600;
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {{
        font-weight: 700;
        color: {config.THEME_COLORS["text"]};
    }}

    /* ── Clean container borders ── */
    div[data-testid="stVerticalBlock"] > div[style*="border"] {{
        border-color: {config.THEME_COLORS["border"]} !important;
        border-radius: 10px !important;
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

    /* ── Info callout banner ── */
    .info-callout {{
        background: linear-gradient(90deg, #EFF6FF 0%, #F0F9FF 100%);
        border-left: 4px solid {config.THEME_COLORS["secondary"]};
        padding: 12px 16px;
        border-radius: 6px;
        margin-bottom: 14px;
        font-size: 0.9rem;
        color: {config.THEME_COLORS["text"]};
    }}

    /* ── KPI accent strip on cards ── */
    .kpi-card {{
        background: #FFFFFF;
        border: 1px solid {config.THEME_COLORS["border"]};
        border-radius: 10px;
        padding: 18px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        position: relative;
        overflow: hidden;
        transition: box-shadow 0.2s ease;
    }}
    .kpi-card:hover {{
        box-shadow: 0 4px 14px rgba(0,0,0,0.08);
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
        font-weight: 600;
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 4px;
    }}
    .kpi-card .kpi-value {{
        color: {config.THEME_COLORS["text"]};
        font-weight: 800;
        font-size: 1.5rem;
        line-height: 1.2;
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
        box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }}
    .finding-card .rule-header {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
    }}
    .finding-card .rule-name {{
        font-weight: 700;
        font-size: 0.95rem;
        color: {config.THEME_COLORS["text"]};
    }}
    .finding-card .rule-points {{
        font-weight: 700;
        font-size: 0.82rem;
        padding: 2px 10px;
        border-radius: 20px;
    }}
    .finding-card .rule-explanation {{
        color: #334155;
        font-size: 0.9rem;
        margin: 6px 0;
        line-height: 1.5;
    }}
    .finding-card .rule-evidence {{
        color: {config.THEME_COLORS["muted"]};
        font-size: 0.78rem;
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

    /* ── Tabs visual refinement ── */
    button[data-baseweb="tab"] {{
        font-weight: 600;
        font-size: 0.88rem;
    }}

    /* ── Sidebar polish ── */
    section[data-testid="stSidebar"] {{
        background: linear-gradient(180deg, #F8FAFC 0%, #F1F5F9 100%);
    }}
    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2 {{
        color: {config.THEME_COLORS["primary"]};
    }}

    /* ── Dataframe alternating rows ── */
    div[data-testid="stDataFrame"] table tbody tr:nth-child(even) {{
        background-color: #F8FAFC;
    }}
    </style>
    """
