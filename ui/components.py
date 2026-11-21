"""
Reusable UI display components and formatters.

Reads: Input values and configuration.
Returns: Formatted strings, badges, KPI cards, and empty state widgets.
"""

from typing import Any, Optional
import streamlit as st
from ui.styles import get_severity_color


def format_rupees(paise: Optional[int]) -> str:
    """Format integer paise amount into INR currency string with two decimals."""
    if paise is None:
        return "₹0.00"
    sign = "-" if paise < 0 else ""
    abs_paise = abs(paise)
    rupees = abs_paise // 100
    remainder = abs_paise % 100
    return f"{sign}₹{rupees:,}.{remainder:02d}"


def format_count(count: Optional[int]) -> str:
    """Format an integer count with comma thousand separators."""
    if count is None:
        return "0"
    return f"{count:,}"


def render_severity_badge(severity: str) -> None:
    """Render a pill-shaped severity badge with contextual color."""
    color = get_severity_color(severity)
    st.markdown(
        f'<span class="severity-badge" style="background:{color}18; color:{color}; '
        f'border: 1px solid {color}50;">{severity}</span>',
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    accent: str = "blue",
    subtitle: str = "",
) -> None:
    """Render a styled KPI card with a colored accent bar."""
    sub_html = f'<div style="color:#64748B;font-size:0.78rem;margin-top:4px;">{subtitle}</div>' if subtitle else ""
    st.markdown(
        f"""<div class="kpi-card accent-{accent}">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            {sub_html}
        </div>""",
        unsafe_allow_html=True,
    )


def render_kpi(
    label: str,
    value: str,
    help_text: Optional[str] = None,
    delta: Optional[str] = None,
) -> None:
    """Render a standard metric card."""
    st.metric(label=label, value=value, delta=delta, help=help_text)


def render_progress_bar(pct: float, color: str = "#3B82F6", label: str = "") -> None:
    """Render a minimal horizontal progress bar."""
    clamped = max(0.0, min(100.0, pct))
    label_html = f'<span style="font-size:0.78rem;color:#64748B;margin-bottom:2px;display:block;">{label}</span>' if label else ""
    st.markdown(
        f"""{label_html}<div class="progress-track">
            <div class="progress-fill" style="width:{clamped:.1f}%;background:{color};"></div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_empty_state(message: str = "No records match these filters.") -> None:
    """Render a friendly empty state message."""
    st.info(f"ℹ️ {message}")


def render_filter_summary(active_count: int, on_clear_callback: Any) -> None:
    """Render the active filters summary line with a Clear button."""
    col1, col2 = st.columns([6, 1])
    with col1:
        if active_count > 0:
            st.caption(f"🔘 **{active_count}** filter{'s' if active_count != 1 else ''} active")
        else:
            st.caption("No filters applied — showing all data")
    with col2:
        if active_count > 0:
            st.button("✕ Clear", on_click=on_clear_callback, key="btn_clear_filters")
