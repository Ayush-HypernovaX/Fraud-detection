"""
Session state initialization and access helpers.

Reads: Streamlit session state.
Returns: Typed accessors and mutators for global UI state.
"""

from typing import Any, Dict, Optional
import streamlit as st

_WIDGET_DEFAULTS = {
    "sb_merchants": [],
    "sb_categories": [],
    "sb_methods": [],
    "sb_channels": [],
    "sb_severities": [],
    "sb_date_range": (),
}


def _empty_filters() -> Dict[str, Any]:
    """Return a fresh empty filter dictionary."""
    return {
        "date_range": None,
        "merchants": [],
        "categories": [],
        "payment_methods": [],
        "channels": [],
        "severities": [],
        "rule": None,
    }


def init_session_state() -> None:
    """Initialize default session state keys if not already present."""
    if "selected_payment_id" not in st.session_state:
        st.session_state["selected_payment_id"] = None

    if "filters" not in st.session_state:
        st.session_state["filters"] = _empty_filters()

    if "show_validation" not in st.session_state:
        st.session_state["show_validation"] = False

    if "pipeline_run_counter" not in st.session_state:
        st.session_state["pipeline_run_counter"] = 0

    for k, default_val in _WIDGET_DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = list(default_val) if isinstance(default_val, list) else default_val

    if "sb_show_validation" not in st.session_state:
        st.session_state["sb_show_validation"] = st.session_state["show_validation"]


def get_selected_payment_id() -> Optional[str]:
    """Return the currently selected payment ID, if any."""
    return st.session_state.get("selected_payment_id")


def set_selected_payment_id(payment_id: Optional[str]) -> None:
    """Set the currently selected payment ID."""
    st.session_state["selected_payment_id"] = payment_id


def get_filters() -> Dict[str, Any]:
    """Return a dictionary of the active sidebar filters."""
    return st.session_state.get("filters", _empty_filters())


def clear_filters() -> None:
    """Reset all sidebar filters and bound widget keys to default empty states."""
    st.session_state["filters"] = _empty_filters()
    for k, default_val in _WIDGET_DEFAULTS.items():
        st.session_state[k] = list(default_val) if isinstance(default_val, list) else default_val
