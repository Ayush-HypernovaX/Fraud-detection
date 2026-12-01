"""
Global sidebar filters and pipeline trigger component.

Reads: Database metadata (merchants, categories, etc.) via store.
Returns: Active filter selections stored into session state.
"""

from typing import Any, Dict
import streamlit as st
import config
from ui.state import init_session_state, clear_filters


def render_sidebar(store_module: Any = None, pipeline_runner: Any = None) -> Dict[str, Any]:
    """Render branded sidebar navigation header, filters, and pipeline control."""
    init_session_state()

    # Branded header
    latest_run = None
    merchant_options = []
    if store_module is not None:
        try:
            latest_run = store_module.get_latest_run()
            merchant_options = store_module.get_merchant_ids()
        except Exception:
            latest_run = None
            merchant_options = []

    run_badge = (
        f"Seed {latest_run['seed']} · {latest_run['run_id'][:10]}"
        if latest_run
        else "Not initialized"
    )
    st.sidebar.markdown(
        f"""<div class="sidebar-brand">
            <div class="sidebar-brand-title">🛡️ SentinelPay</div>
            <div class="sidebar-brand-sub">Transaction Anomaly Monitor</div>
            <div class="sidebar-run-pill">● {run_badge}</div>
        </div>""",
        unsafe_allow_html=True,
    )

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
            "Confirm re-run (keeps review decisions)",
            key="chk_confirm_rerun",
        )
        if st.button("Execute Pipeline", type="primary", disabled=not confirm_rerun, width="stretch"):
            if pipeline_runner is not None:
                with st.spinner("Executing pipeline..."):
                    try:
                        res = pipeline_runner(seed=int(seed_input))
                        st.session_state["pipeline_run_counter"] = (
                            st.session_state.get("pipeline_run_counter", 0) + 1
                        )
                        st.cache_data.clear()
                        st.success(f"Completed: {res.get('payments', 0):,} payments")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Pipeline error: {e}")
            else:
                st.warning("Pipeline runner not connected.")

    st.sidebar.divider()
    st.sidebar.markdown("##### Global Filters")

    # Guard multiselect state against stale merchant IDs across seed changes
    st.session_state["sb_merchants"] = [
        m for m in st.session_state.get("sb_merchants", []) if m in merchant_options
    ]

    selected_merchants = st.sidebar.multiselect(
        "Merchants",
        options=merchant_options,
        key="sb_merchants",
        placeholder="All merchants",
    )

    selected_categories = st.sidebar.multiselect(
        "Merchant Category",
        options=config.MERCHANT_CATEGORIES,
        key="sb_categories",
        placeholder="All categories",
    )

    selected_methods = st.sidebar.multiselect(
        "Payment Method",
        options=config.PAYMENT_METHODS,
        key="sb_methods",
        placeholder="All methods",
    )

    selected_channels = st.sidebar.multiselect(
        "Channel",
        options=config.CHANNELS,
        key="sb_channels",
        placeholder="All channels",
    )

    severity_options = [band[0] for band in config.SEVERITY_BANDS if band[0] != "ROUTINE"]
    selected_severities = st.sidebar.multiselect(
        "Severity",
        options=severity_options,
        key="sb_severities",
        placeholder="All severities",
    )

    date_val = st.sidebar.date_input(
        "Event Date Range",
        key="sb_date_range",
    )

    # Validation toggle
    st.sidebar.divider()
    show_val = st.sidebar.toggle(
        "Show synthetic truth validation",
        key="sb_show_validation",
        help="Reveal precision/recall benchmark metrics against synthetic ground truth on Overview.",
    )
    st.session_state["show_validation"] = show_val

    # Sync filters dictionary
    current_rule = st.session_state["filters"].get("rule")
    date_range = date_val if isinstance(date_val, (list, tuple)) and len(date_val) == 2 else None

    st.session_state["filters"].update({
        "merchants": selected_merchants,
        "categories": selected_categories,
        "payment_methods": selected_methods,
        "channels": selected_channels,
        "severities": selected_severities,
        "date_range": date_range,
        "rule": current_rule,
    })

    active_count = sum(
        bool(v) for v in st.session_state["filters"].values()
    )

    if active_count > 0:
        st.sidebar.button(
            f"✕ Clear all filters ({active_count})",
            key="sb_clear_filters",
            on_click=clear_filters,
            width="stretch",
        )

    return st.session_state["filters"]
