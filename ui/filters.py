"""
Global sidebar filters and pipeline trigger component.

Reads: Database metadata (merchants, categories, etc.) via store.
Returns: Active filter selections stored into session state.
"""

from typing import Any, Dict
import streamlit as st
import config
from ui.state import get_filters, clear_filters


def render_sidebar(store_module: Any = None, pipeline_runner: Any = None) -> Dict[str, Any]:
    """Render global sidebar filters and pipeline re-run control."""
    st.sidebar.title("Controls & Filters")

    # Pipeline re-run section
    with st.sidebar.expander("🔄 Re-run Pipeline", expanded=False):
        seed_input = st.number_input(
            "Random Seed",
            min_value=1,
            max_value=999999,
            value=config.SEED_DEFAULT,
            step=1,
            key="input_seed",
        )
        confirm_rerun = st.checkbox(
            "Confirm re-run (preserves review decisions)",
            key="chk_confirm_rerun",
        )
        if st.button("Execute Pipeline", type="primary", disabled=not confirm_rerun):
            if pipeline_runner is not None:
                with st.spinner("Executing pipeline with seed..."):
                    try:
                        res = pipeline_runner(seed=int(seed_input))
                        st.session_state["pipeline_run_counter"] = (
                            st.session_state.get("pipeline_run_counter", 0) + 1
                        )
                        st.cache_data.clear()
                        st.success(f"Pipeline completed: {res.get('payments', 0)} payments!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Pipeline error: {e}")
            else:
                st.warning("Pipeline runner not hooked up.")

    st.sidebar.divider()
    st.sidebar.subheader("Filters")

    current_filters = get_filters()

    # Merchants & options
    merchant_options = []
    if store_module is not None:
        try:
            merchant_options = store_module.get_merchant_ids()
        except Exception:
            merchant_options = []

    # Category options
    category_options = config.MERCHANT_CATEGORIES
    payment_method_options = config.PAYMENT_METHODS
    channel_options = config.CHANNELS
    severity_options = [band[0] for band in config.SEVERITY_BANDS if band[0] != "ROUTINE"]

    selected_merchants = st.sidebar.multiselect(
        "Merchants",
        options=merchant_options,
        default=current_filters.get("merchants", []),
        key="sb_merchants",
    )

    selected_categories = st.sidebar.multiselect(
        "Merchant Category",
        options=category_options,
        default=current_filters.get("categories", []),
        key="sb_categories",
    )

    selected_methods = st.sidebar.multiselect(
        "Payment Method",
        options=payment_method_options,
        default=current_filters.get("payment_methods", []),
        key="sb_methods",
    )

    selected_channels = st.sidebar.multiselect(
        "Channel",
        options=channel_options,
        default=current_filters.get("channels", []),
        key="sb_channels",
    )

    selected_severities = st.sidebar.multiselect(
        "Severity",
        options=severity_options,
        default=current_filters.get("severities", []),
        key="sb_severities",
    )

    # Date range selector
    date_val = st.sidebar.date_input(
        "Event Date Range",
        value=[],
        key="sb_date_range",
    )

    # Validation toggle
    st.sidebar.divider()
    show_val = st.sidebar.toggle(
        "Show validation (synthetic truth)",
        value=st.session_state.get("show_validation", False),
        key="sb_show_validation",
    )
    st.session_state["show_validation"] = show_val

    # Update session_state filters
    st.session_state["filters"]["merchants"] = selected_merchants
    st.session_state["filters"]["categories"] = selected_categories
    st.session_state["filters"]["payment_methods"] = selected_methods
    st.session_state["filters"]["channels"] = selected_channels
    st.session_state["filters"]["severities"] = selected_severities
    st.session_state["filters"]["date_range"] = (
        date_val if isinstance(date_val, (list, tuple)) and len(date_val) == 2 else None
    )

    # Calculate active count
    active_count = sum(
        [
            1 if selected_merchants else 0,
            1 if selected_categories else 0,
            1 if selected_methods else 0,
            1 if selected_channels else 0,
            1 if selected_severities else 0,
            1 if st.session_state["filters"]["date_range"] else 0,
            1 if current_filters.get("rule") else 0,
        ]
    )

    if active_count > 0:
        if st.sidebar.button("Clear all filters", key="sb_clear_filters"):
            clear_filters()
            st.rerun()

    return st.session_state["filters"]
