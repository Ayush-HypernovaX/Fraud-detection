"""
Overview page rendering transaction metrics, trends, and rule distributions.

Reads: Aggregated ledger and findings data via store and measures.
Returns: Interactive Streamlit UI components and Plotly charts.
"""

from typing import Dict, Any, Optional
import pandas as pd
import streamlit as st
from pipeline import store, measures
from ui import charts, components
from ui.state import get_filters, clear_filters


@st.cache_data(show_spinner=False)
def _cached_measures(run_id: Optional[str]) -> Dict[str, Any]:
    """Retrieve computed summary measures keyed on latest pipeline run ID."""
    return measures.compute_summary_measures()


@st.cache_data(show_spinner=False)
def _cached_daily(run_id: Optional[str], filters: Dict[str, Any]):
    """Retrieve daily summary dataset."""
    return store.get_daily_summary(filters)


@st.cache_data(show_spinner=False)
def _cached_lifecycle(run_id: Optional[str], filters: Dict[str, Any]):
    """Retrieve lifecycle distribution dataset."""
    return store.get_lifecycle_distribution(filters)


@st.cache_data(show_spinner=False)
def _cached_rules(run_id: Optional[str], filters: Dict[str, Any]):
    """Retrieve findings by rule dataset."""
    return store.get_findings_by_rule(filters)


@st.cache_data(show_spinner=False)
def _cached_merchants(run_id: Optional[str]):
    """Retrieve merchant performance stats."""
    return store.get_merchant_stats()


@st.cache_data(show_spinner=False)
def _cached_heatmap(run_id: Optional[str], filters: Dict[str, Any]):
    """Retrieve temporal heatmap dataset."""
    return store.get_temporal_heatmap(filters)


def render() -> None:
    """Render the Overview monitoring dashboard page."""
    st.title("🛡️ Transaction Monitoring Overview")
    st.caption("Executive visibility into transaction volumes, lifecycle health, break rates, and explainable anomalies.")

    filters = get_filters()
    active_count = sum(1 for v in filters.values() if v)
    components.render_filter_summary(active_count, clear_filters, filters)

    latest_run = store.get_latest_run()
    run_id = latest_run["run_id"] if latest_run else None
    if not run_id:
        components.render_empty_state("No transaction data available. Click 'Re-run Pipeline' in the sidebar to initialize.")
        return

    m = _cached_measures(run_id)
    if not m or m.get("total_payments", 0) == 0:
        components.render_empty_state("No payments found matching current scope.")
        return

    # ── KPI Strip (custom accent cards) ──
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        components.render_kpi_card("Total Payments", components.format_count(m.get("total_payments")), accent="blue", subtitle="Evaluated in ledger")
    with k2:
        components.render_kpi_card("Captured Value", components.format_rupees(int(round(m.get("total_captured_rupees", 0) * 100))), accent="green", subtitle="Gross settled value")
    with k3:
        components.render_kpi_card("Net Settlement", components.format_rupees(int(round(m.get("total_net_rupees", 0) * 100))), accent="green", subtitle="After completed refunds")
    with k4:
        break_pct = m.get("M1_break_rate", 0.0) * 100
        accent = "red" if break_pct > 10 else "amber" if break_pct > 5 else "green"
        components.render_kpi_card("Break Rate (M1)", f"{break_pct:.2f}%", accent=accent, subtitle=f"{m.get('M1_break_count', 0):,} lifecycle breaks")

    st.write("")

    k5, k6, k7, k8 = st.columns(4)
    with k5:
        components.render_kpi_card("Money at Risk (M2)", components.format_rupees(int(round(m.get("M2_money_at_risk_rupees", 0) * 100))), accent="red", subtitle="Non-overlapping exposure")
    with k6:
        components.render_kpi_card("Review Queue (M7)", components.format_count(m.get("M7_queue_size")), accent="amber", subtitle="Risk score ≥ 20")
    with k7:
        retry_pct = m.get("M3_retry_success_rate", 0.0) * 100
        components.render_kpi_card("Retry Success (M3)", f"{retry_pct:.1f}%", accent="green", subtitle="Recovered failed payments")
    with k8:
        q_size = m.get("M7_queue_size", 0)
        reviewed = m.get("M8_reviewed_count", 0) or 0
        rev_pct = (reviewed / q_size * 100) if q_size > 0 else 0.0
        components.render_kpi_card("Review Progress", f"{rev_pct:.0f}%", accent="blue", subtitle=f"{reviewed:,} of {q_size:,} triaged")

    st.divider()

    # ── Headline Story ──
    sev_counts = m.get("M7_severity_counts", {})
    crit = sev_counts.get("CRITICAL", 0)
    high = sev_counts.get("HIGH", 0)
    med = sev_counts.get("MEDIUM", 0)

    col_story1, col_story2 = st.columns([1, 1])
    with col_story1:
        st.markdown(
            f"""<div style="background:linear-gradient(135deg,#F0FDF4,#ECFDF5);border:1px solid #BBF7D0;border-radius:10px;padding:18px 22px;height:100%;">
                <h4 style="color:#166534;margin:0 0 10px 0;font-size:1rem;">✅ Routine & Handled Traffic</h4>
                <ul style="color:#15803D;font-size:0.9rem;margin:0;padding-left:20px;line-height:1.8;">
                    <li><strong>Duplicate Noise Filtered (M6):</strong> {m.get('M6_duplicate_noise_count', 0):,} drops ({m.get('M6_duplicate_noise_pct', 0.0):.1f}%)</li>
                    <li><strong>Idempotent Redeliveries (L2):</strong> De-duplicated automatically</li>
                    <li><strong>Successful Retries (M3):</strong> {m.get('M3_retry_success_payments', 0):,} recovered cleanly</li>
                    <li><strong>Partial Refund Share (M5):</strong> {m.get('M5_partial_refund_share', 0.0) * 100:.1f}% legitimate settlements</li>
                </ul>
            </div>""",
            unsafe_allow_html=True,
        )
    with col_story2:
        st.markdown(
            f"""<div style="background:linear-gradient(135deg,#FEF2F2,#FFF1F2);border:1px solid #FECACA;border-radius:10px;padding:18px 22px;height:100%;">
                <h4 style="color:#991B1B;margin:0 0 10px 0;font-size:1rem;">🔴 Prioritized for Investigation</h4>
                <p style="color:#B91C1C;font-size:0.9rem;margin:0 0 12px 0;">
                    <strong>{m.get('M7_queue_size', 0):,} payments</strong> require manual triage across severity tiers:
                </p>
                <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
                    <span style="background:#FEE2E2;color:#991B1B;padding:4px 12px;border-radius:20px;font-size:0.78rem;font-weight:700;">CRITICAL {crit}</span>
                    <span style="background:#FFEDD5;color:#EA580C;padding:4px 12px;border-radius:20px;font-size:0.78rem;font-weight:700;">HIGH {high}</span>
                    <span style="background:#FEF3C7;color:#D97706;padding:4px 12px;border-radius:20px;font-size:0.78rem;font-weight:700;">MEDIUM {med}</span>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )
        if st.button("🔍 Go to Review Queue →", key="btn_overview_to_queue", width="stretch"):
            st.switch_page("pages/review_queue.py")

    # ── Optional Synthetic Ground Truth Validation Panel ──
    if st.session_state.get("show_validation") and m.get("M8_quality"):
        st.divider()
        q_metrics = m["M8_quality"]
        st.markdown("##### 🧪 Synthetic Ground-Truth Validation (M8)")
        v1, v2, v3, v4 = st.columns(4)
        with v1:
            components.render_kpi_card("Queue Precision", f"{q_metrics.get('overall_precision', 0)*100:.1f}%", accent="green", subtitle="Target ≥ 70%")
        with v2:
            components.render_kpi_card("Overall Recall", f"{q_metrics.get('overall_recall', 0)*100:.1f}%", accent="blue", subtitle="Injected anomalies")
        with v3:
            components.render_kpi_card("True Positives", f"{q_metrics.get('true_positives', 0):,}", accent="green")
        with v4:
            components.render_kpi_card("False Positives", f"{q_metrics.get('false_positives', 0):,}", accent="amber")

        per_type = q_metrics.get("per_type_recall", {})
        if per_type:
            val_rows = [
                {"Anomaly Type": k, "Injected": v["count"], "Detected": v["detected"], "Recall (%)": round(v["recall"] * 100, 1)}
                for k, v in sorted(per_type.items())
            ]
            st.dataframe(pd.DataFrame(val_rows), width="stretch", hide_index=True)

    st.divider()

    # ── Charts Grid ──
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.markdown("##### 📈 Daily Transaction Trends & Anomalies")
        df_daily = _cached_daily(run_id, filters)
        if df_daily.empty:
            components.render_empty_state()
        else:
            st.plotly_chart(charts.fig_daily_trend(df_daily), width="stretch")

    with chart_col2:
        st.markdown("##### 🔄 Lifecycle State Distribution")
        df_life = _cached_lifecycle(run_id, filters)
        if df_life.empty:
            components.render_empty_state()
        else:
            st.plotly_chart(charts.fig_lifecycle_distribution(df_life), width="stretch")

    chart_col3, chart_col4 = st.columns(2)

    with chart_col3:
        st.markdown("##### 📋 Anomaly Findings by Rule")
        df_rules = _cached_rules(run_id, filters)
        if df_rules.empty:
            components.render_empty_state()
        else:
            st.plotly_chart(charts.fig_findings_by_rule(df_rules), width="stretch")
            rule_options = ["None"] + df_rules["rule_name"].tolist()
            chosen_rule = st.selectbox("Inspect cases for rule:", options=rule_options, key="sb_rule_inspect")
            if chosen_rule != "None":
                if st.button(f"→ Open Queue filtered to {chosen_rule}", key="btn_open_rule_queue"):
                    st.session_state["filters"]["rule"] = chosen_rule
                    st.switch_page("pages/review_queue.py")

    with chart_col4:
        st.markdown("##### 🏪 Top 10 Merchants by Exposure")
        df_merch = _cached_merchants(run_id)
        if df_merch.empty:
            components.render_empty_state()
        else:
            st.plotly_chart(charts.fig_merchant_exposure(df_merch), width="stretch")

    chart_col5, chart_col6 = st.columns(2)

    with chart_col5:
        st.markdown("##### 🎯 Severity Distribution")
        df_sev = pd.DataFrame([{"severity": k, "count": v} for k, v in sev_counts.items() if v > 0])
        if df_sev.empty:
            components.render_empty_state()
        else:
            st.plotly_chart(charts.fig_severity_donut(df_sev), width="stretch")

    with chart_col6:
        st.markdown("##### 🕐 Anomaly Temporal Heatmap")
        df_heat = _cached_heatmap(run_id, filters)
        if df_heat.empty:
            components.render_empty_state()
        else:
            st.plotly_chart(charts.fig_time_heatmap(df_heat), width="stretch")

    st.divider()

    # ── Interpretation ──
    st.markdown("##### 💡 Analytical Interpretation")
    st.info(measures.generate_interpretation(m))


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
