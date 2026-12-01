"""
Reusable UI display components and formatters.

Reads: Input values and configuration.
Returns: Formatted strings, badges, KPI cards, and empty state widgets.
"""

from html import escape
from typing import Any, Dict, Optional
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
        f'border: 1px solid {color}50;">{escape(severity)}</span>',
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    accent: str = "blue",
    subtitle: str = "",
) -> None:
    """Render a styled KPI card with a colored accent bar."""
    sub_html = f'<div class="kpi-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""<div class="kpi-card accent-{escape(accent)}">
            <div class="kpi-label">{escape(label)}</div>
            <div class="kpi-value">{escape(value)}</div>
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
    label_html = (
        f'<span style="font-size:0.78rem;color:#64748B;margin-bottom:4px;display:block;">{escape(label)}</span>'
        if label
        else ""
    )
    st.markdown(
        f"""{label_html}<div class="progress-track">
            <div class="progress-fill" style="width:{clamped:.1f}%;background:{color};"></div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_empty_state(message: str = "No records match these filters.") -> None:
    """Render a friendly empty state message."""
    st.info(f"ℹ️ {message}")


def render_filter_summary(
    active_count: int,
    on_clear_callback: Any,
    filters: Optional[Dict[str, Any]] = None,
) -> None:
    """Render active filter chips alongside a one-click Clear button."""
    col1, col2 = st.columns([6, 1])
    with col1:
        if active_count == 0:
            st.caption("Showing full portfolio — no sidebar filters active")
        else:
            chips = []
            if filters:
                label_map = [
                    ("merchants", "Merchants"),
                    ("categories", "Category"),
                    ("payment_methods", "Method"),
                    ("channels", "Channel"),
                    ("severities", "Severity"),
                ]
                for key, title in label_map:
                    vals = filters.get(key)
                    if vals:
                        shown = ", ".join(vals[:2]) + (f" +{len(vals)-2}" if len(vals) > 2 else "")
                        chips.append(f'<span class="filter-chip">{title}: {escape(shown)}</span>')
                if filters.get("date_range") and len(filters["date_range"]) == 2:
                    d0, d1 = filters["date_range"]
                    chips.append(f'<span class="filter-chip">Dates: {escape(str(d0))} → {escape(str(d1))}</span>')
                if filters.get("rule"):
                    chips.append(f'<span class="filter-chip">Rule: {escape(str(filters["rule"]))}</span>')

            if chips:
                st.markdown(f'<div class="filter-strip">{"".join(chips)}</div>', unsafe_allow_html=True)
            else:
                st.caption(f"🔘 **{active_count}** filter{'s' if active_count != 1 else ''} active")
    with col2:
        if active_count > 0:
            st.button("✕ Clear", on_click=on_clear_callback, key="btn_clear_filters", width="stretch")
