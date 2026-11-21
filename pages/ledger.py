"""
Reconciled payment ledger inspection page.

Reads: Ledger table with status mismatch and break flags via store.
Returns: Searchable ledger table, quick toggles, and detail drawer.
"""

import streamlit as st
from pipeline import store
from ui import components, charts
from ui.state import get_filters, clear_filters, set_selected_payment_id


def render() -> None:
    """Render the Reconciled Payment Ledger page."""
    st.title("📑 Reconciled Payment Ledger")
    st.caption("One row per payment reconciling authorize, capture, void/fail, and refund events.")

    filters = get_filters()
    active_count = sum(1 for k, v in filters.items() if v)
    components.render_filter_summary(active_count, clear_filters)

    # ── Controls ──
    col_ctrl1, col_ctrl2 = st.columns([3, 1])
    with col_ctrl1:
        search_query = st.text_input("🔍 Search by Payment, Customer, or Merchant ID:", key="ledger_search")
    with col_ctrl2:
        quick_filter = st.selectbox(
            "Quick Filter",
            options=["All Records", "Only breaks", "Only retries", "Only refunded", "Net < 0"],
            key="ledger_quick_filter",
        )

    toggle_map = {"Only breaks": "breaks", "Only retries": "retries", "Only refunded": "refunded", "Net < 0": "negative_net"}
    toggle_arg = toggle_map.get(quick_filter)

    df = store.get_ledger(filters=filters, quick_toggle=toggle_arg, search_term=search_query, limit=1000)

    if df.empty:
        components.render_empty_state("No ledger records match the selected criteria.")
        return

    # ── Summary strip ──
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        components.render_kpi_card("Records", f"{len(df):,}", accent="blue")
    with s2:
        total_captured = df["captured_minor"].sum()
        components.render_kpi_card("Total Captured", components.format_rupees(int(total_captured)), accent="green")
    with s3:
        total_refunded = df["refunded_minor"].sum()
        components.render_kpi_card("Total Refunded", components.format_rupees(int(total_refunded)), accent="amber")
    with s4:
        breaks = int((df.get("status_mismatch", 0) == 1).sum()) if "status_mismatch" in df.columns else 0
        components.render_kpi_card("Breaks", f"{breaks:,}", accent="red")

    st.write("")

    # ── Ledger table ──
    display_df = df.copy()
    display_df["Captured (₹)"] = (display_df["captured_minor"] / 100.0).apply(lambda x: f"₹{x:,.2f}")
    display_df["Refunded (₹)"] = (display_df["refunded_minor"] / 100.0).apply(lambda x: f"₹{x:,.2f}")
    display_df["Net (₹)"] = (display_df["net_minor"] / 100.0).apply(lambda x: f"₹{x:,.2f}")
    display_df["Settled (₹)"] = (display_df["settled_minor"].fillna(0) / 100.0).apply(lambda x: f"₹{x:,.2f}")

    table_cols = [
        "payment_id", "customer_id", "merchant_name", "channel", "payment_method",
        "Captured (₹)", "Refunded (₹)", "Net (₹)", "expected_state", "reported_status",
        "current_decision", "recon_flags"
    ]
    renamed_cols = {
        "payment_id": "Payment ID", "customer_id": "Customer", "merchant_name": "Merchant",
        "channel": "Channel", "payment_method": "Method",
        "expected_state": "Expected", "reported_status": "Reported",
        "current_decision": "Decision", "recon_flags": "Flags",
    }

    st.caption("Click a row to inspect its lifecycle drawer.")
    event = st.dataframe(
        display_df[table_cols].rename(columns=renamed_cols),
        use_container_width=True, hide_index=True,
        selection_mode="single-row", on_select="rerun",
        key="ledger_table",
    )

    # ── CSV Download ──
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="📥 Download as CSV", data=csv_bytes,
        file_name="reconciled_ledger_export.csv", mime="text/csv",
        key="btn_download_ledger",
    )

    # ── Detail Drawer ──
    selected_rows = event.selection.rows if event and event.selection else []
    if selected_rows:
        selected_pid = df.iloc[selected_rows[0]]["payment_id"]

        st.divider()
        st.markdown(f"##### 🔎 Lifecycle Drawer: `{selected_pid}`")

        case_data = store.get_case(selected_pid)
        l_rec = case_data.get("ledger")

        badge_col1, badge_col2, badge_col3 = st.columns(3)
        with badge_col1:
            st.metric("Expected State", l_rec.get("expected_state"))
        with badge_col2:
            st.metric("Reported Status", l_rec.get("reported_status") or "MISSING")
        with badge_col3:
            is_mismatch = l_rec.get("status_mismatch") == 1
            css_cls = "status-mismatch" if is_mismatch else "status-match"
            icon = "⚠️ MISMATCH" if is_mismatch else "✅ RECONCILED"
            st.markdown(f'<div style="margin-top:20px;" class="{css_cls}">{icon}</div>', unsafe_allow_html=True)

        fig_time = charts.fig_case_timeline(case_data["events"], case_data["refunds"])
        st.plotly_chart(fig_time, use_container_width=True)

        if st.button("🔍 Open Full Case Detail", key="btn_open_case_from_ledger"):
            set_selected_payment_id(selected_pid)
            st.switch_page("pages/case_detail.py")


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
