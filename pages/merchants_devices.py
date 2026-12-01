"""
Merchants and devices analysis page.

Reads: Merchant metrics and device risk profiles via store.
Returns: Interactive tables and drill-down risk views.
"""

import streamlit as st
from pipeline import store
from ui import components, charts
from ui.state import get_filters, clear_filters


def render() -> None:
    """Render the Merchants & Devices monitoring page."""
    st.title("🏪 Merchants & Devices Risk Profiles")
    st.caption("Inspect merchant performance, refund anomalies, and shared device clusters.")

    filters = get_filters()
    active_count = sum(1 for v in filters.values() if v)
    components.render_filter_summary(active_count, clear_filters, filters)

    tab_merchants, tab_devices, tab_velocity = st.tabs([
        "🏪 Merchant Portfolios", "📱 Device Clusters", "⚡ Customer Velocity"
    ])

    with tab_merchants:
        st.markdown("##### Merchant Performance & Refund Analysis")

        df_merchants = store.get_merchant_stats()
        if df_merchants.empty:
            components.render_empty_state("No merchant records available.")
        else:
            m1, m2, m3 = st.columns(3)
            with m1:
                components.render_kpi_card("Total Merchants", str(len(df_merchants)), accent="blue")
            with m2:
                avg_break = df_merchants["break_rate"].mean() * 100
                components.render_kpi_card("Avg Break Rate", f"{avg_break:.1f}%", accent="amber")
            with m3:
                total_exp = df_merchants["exposure_rupees"].sum()
                components.render_kpi_card("Total Exposure", f"₹{total_exp:,.0f}", accent="red")

            st.write("")
            st.caption("Select a merchant row to view its daily refund trajectory and flagged cases.")

            display_m = df_merchants.copy()
            display_m["Captured (₹)"] = display_m["captured_rupees"].apply(lambda x: f"₹{x:,.2f}")
            display_m["At Risk (₹)"] = display_m["exposure_rupees"].apply(lambda x: f"₹{x:,.2f}")
            display_m["Refund Rate"] = (display_m["refund_rate"] * 100.0).apply(lambda x: f"{x:.2f}%")
            display_m["Break Rate"] = (display_m["break_rate"] * 100.0).apply(lambda x: f"{x:.2f}%")

            m_cols = [
                "merchant_id", "merchant_name", "category", "risk_tier",
                "total_payments", "Captured (₹)", "Refund Rate", "Break Rate", "At Risk (₹)"
            ]
            renamed_m = {
                "merchant_id": "ID", "merchant_name": "Name", "category": "Category",
                "risk_tier": "Risk Tier", "total_payments": "Payments",
            }

            event_m = st.dataframe(
                display_m[m_cols].rename(columns=renamed_m),
                width="stretch", hide_index=True,
                selection_mode="single-row", on_select="rerun",
                key="merchants_table",
            )

            selected_m_rows = event_m.selection.rows if event_m and event_m.selection else []
            if selected_m_rows:
                sel_m_idx = selected_m_rows[0]
                sel_mid = df_merchants.iloc[sel_m_idx]["merchant_id"]
                sel_mname = df_merchants.iloc[sel_m_idx]["merchant_name"]

                st.divider()
                st.markdown(f"##### 📊 Drill-down: {sel_mname}")

                med_rate = float(df_merchants["refund_rate"].median()) if not df_merchants.empty else 0.0

                m_daily = store.get_daily_summary(filters={"merchants": [sel_mid]})
                if not m_daily.empty:
                    m_daily["refund_rate"] = m_daily["refunded_rupees"] / m_daily["captured_rupees"].replace(0, 1)
                    st.plotly_chart(charts.fig_merchant_refund_trend(m_daily, med_rate), width="stretch")

                m_queue = store.get_queue(min_score=1, filters={"merchants": [sel_mid]})
                if not m_queue.empty:
                    st.caption(f"Flagged cases ({len(m_queue)}):")
                    st.dataframe(
                        m_queue[["rank", "payment_id", "risk_score", "severity", "rule_names", "current_decision"]],
                        width="stretch", hide_index=True,
                    )
                else:
                    st.info("No flagged cases for this merchant.")

    with tab_devices:
        st.markdown("##### Device Clusters & Multi-Accounting")

        df_devices = store.get_device_stats()
        if df_devices.empty:
            components.render_empty_state("No device data available.")
        else:
            shared = df_devices[df_devices["distinct_customers_30d"] >= 5]
            d1, d2 = st.columns(2)
            with d1:
                components.render_kpi_card("Total Devices", str(len(df_devices)), accent="blue")
            with d2:
                components.render_kpi_card("Shared Devices (5+ users)", str(len(shared)), accent="red")

            st.write("")
            st.caption("Select a device row to inspect hardware-linked transactions.")

            dev_display = df_devices.copy()
            dev_display["Failure Rate"] = (dev_display["failed_ratio_30d"] * 100.0).apply(lambda x: f"{x:.1f}%")

            dev_cols = [
                "device_id", "os", "country", "distinct_customers_30d", "txn_count_30d",
                "Failure Rate", "observed_payments", "flagged_payments"
            ]
            renamed_dev = {
                "device_id": "Device ID", "os": "OS", "country": "Country",
                "distinct_customers_30d": "Customers (30d)", "txn_count_30d": "Volume (30d)",
                "observed_payments": "Observed", "flagged_payments": "Flagged",
            }

            event_dev = st.dataframe(
                dev_display[dev_cols].rename(columns=renamed_dev),
                width="stretch", hide_index=True,
                selection_mode="single-row", on_select="rerun",
                key="devices_table",
            )

            selected_d_rows = event_dev.selection.rows if event_dev and event_dev.selection else []
            if selected_d_rows:
                sel_did = df_devices.iloc[selected_d_rows[0]]["device_id"]

                st.divider()
                st.markdown(f"##### 🔎 Device: `{sel_did}`")

                dev_ledger = store.get_ledger(filters={}, search_term=sel_did, limit=50)
                if not dev_ledger.empty:
                    dev_l_disp = dev_ledger.copy()
                    dev_l_disp["Captured (₹)"] = (dev_l_disp["captured_minor"] / 100.0).apply(lambda x: f"₹{x:,.2f}")
                    st.dataframe(
                        dev_l_disp[["payment_id", "customer_id", "first_event_ts", "expected_state", "Captured (₹)"]],
                        width="stretch", hide_index=True,
                    )
                else:
                    st.info("No matching records for this device.")

    with tab_velocity:
        st.markdown("##### Customer Multi-Refund Velocity (R08)")
        st.caption("Customers who triggered 3+ completed refunds in a rolling 24-hour window.")

        r08_queue = store.get_queue(min_score=1, filters={"rule": "REFUND_VELOCITY"})
        if r08_queue.empty:
            components.render_empty_state("No refund velocity spikes detected.")
        else:
            r08_disp = r08_queue.copy()
            r08_disp["Exposure (₹)"] = (r08_disp["exposure_minor"] / 100.0).apply(lambda x: f"₹{x:,.2f}")
            st.dataframe(
                r08_disp[["payment_id", "customer_id", "merchant_name", "risk_score", "Exposure (₹)", "current_decision"]],
                width="stretch", hide_index=True,
            )


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
