"""
Session state initialization and access helpers.

Reads: Streamlit session state.
Returns: Typed accessors and mutators for global UI state.
"""

from typing import Any, Dict, Optional
import streamlit as st


def init_session_state() -> None:
    """Initialize default session state keys if not already present."""
    if "selected_payment_id" not in st.session_state:
        st.session_state["selected_payment_id"] = None

    if "filters" not in st.session_state:
        st.session_state["filters"] = {
            "date_range": None,
            "merchants": [],
            "categories": [],
            "payment_methods": [],
            "channels": [],
            "severities": [],
            "rule": None,
        }

    if "show_validation" not in st.session_state:
        st.session_state["show_validation"] = False

    if "pipeline_run_counter" not in st.session_state:
        st.session_state["pipeline_run_counter"] = 0


def get_selected_payment_id() -> Optional[str]:
    """Return the currently selected payment ID, if any."""
    return st.session_state.get("selected_payment_id")


def set_selected_payment_id(payment_id: Optional[str]) -> None:
    """Set the currently selected payment ID."""
    st.session_state["selected_payment_id"] = payment_id


def get_filters() -> Dict[str, Any]:
    """Return a dictionary of the active sidebar filters."""
    return st.session_state.get("filters", {})


def clear_filters() -> None:
    """Reset all sidebar filters to their default empty states."""
    st.session_state["filters"] = {
        "date_range": None,
        "merchants": [],
        "categories": [],
        "payment_methods": [],
        "channels": [],
        "severities": [],
        "rule": None,
    }
