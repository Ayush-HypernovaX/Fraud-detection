"""
Review queue page for investigator triage and decisioning.

Reads: Scored review queue view and pending decisions via store.
Returns: Ranked review queue, bulk decision actions, and drilldown triggers.
"""

import streamlit as st
import config
from pipeline import store
from ui import components
from ui.state import get_filters, clear_filters, set_selected_payment_id


def render() -> None:
    """Render the Review Queue investigation page."""
    st.title("🔍 Explainable Review Queue")
    st.caption("Ranked anomalies requiring manual triage with transparent rule evidence and bulk decisioning.")

    filters = get_filters()
    active_count = sum(1 for v in filters.values() if v)
    components.render_filter_summary(active_count, clear_filters, filters)

    # ── Controls ──
    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([2, 1, 1])
    with ctrl_col1:
        min_score = st.slider(
            "Minimum Risk Score",
            min_value=1, max_value=100,
            value=config.QUEUE_DEFAULT_MIN_SCORE,
            help="Filter queue items with risk score at or above this threshold.",
            key="slider_min_score",
        )
    with ctrl_col2:
        decision_filter = st.selectbox(
            "Decision Status",
            options=["ALL", "UNREVIEWED", "CONFIRMED_ISSUE", "FALSE_POSITIVE", "NEEDS_ESCALATION", "NEEDS_MORE_INFO"],
            key="queue_decision_filter",
        )
    with ctrl_col3:
        sort_by = st.selectbox(
            "Sort Order",
            options=["priority", "exposure", "rules"],
            format_func=lambda x: {"priority": "⚡ Risk Priority", "exposure": "💰 Money at Risk", "rules": "📋 Rules Fired"}[x],
            key="queue_sort_by",
        )

    queue_df = store.get_queue(
        min_score=min_score, filters=filters,
        decision_filter=decision_filter, sort_by=sort_by,
    )

    if queue_df.empty:
        components.render_empty_state("No flagged payments meet the selected queue criteria.")
        return

    # ── Review progress strip ──
    total = len(queue_df)
    reviewed_count = int((queue_df["current_decision"] != "UNREVIEWED").sum())
    pct_reviewed = (reviewed_count / total * 100.0) if total > 0 else 0.0

    prog_col1, prog_col2, prog_col3 = st.columns([1, 3, 1])
    with prog_col1:
        st.markdown(f"**{total:,}** cases")
    with prog_col2:
        bar_color = "#10B981" if pct_reviewed > 75 else "#F59E0B" if pct_reviewed > 25 else "#EF4444"
        components.render_progress_bar(pct_reviewed, color=bar_color, label=f"Review progress: {reviewed_count:,} of {total:,} ({pct_reviewed:.0f}%)")
    with prog_col3:
        st.markdown(f"**{total - reviewed_count:,}** pending")

    st.caption("Select 1 row to inspect its Case Detail, or select multiple rows for Bulk Decisioning.")

    # ── Queue table ──
    display_df = queue_df.copy()
    display_df["Exposure (₹)"] = (display_df["exposure_minor"] / 100.0).apply(lambda x: f"₹{x:,.2f}")

    table_cols = [
        "rank", "payment_id", "risk_score", "severity", "rules_fired", "rule_names",
        "Exposure (₹)", "customer_id", "merchant_name", "current_decision"
    ]
    renamed_cols = {
        "rank": "#", "payment_id": "Payment ID", "risk_score": "Score",
        "severity": "Severity", "rules_fired": "Rules", "rule_names": "Violations",
        "customer_id": "Customer", "merchant_name": "Merchant", "current_decision": "Status",
    }

    event = st.dataframe(
        display_df[table_cols].rename(columns=renamed_cols),
        width="stretch", hide_index=True,
        selection_mode="multi-row", on_select="rerun",
        column_config={
            "Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d"),
            "#": st.column_config.NumberColumn("#", width="small"),
            "Rules": st.column_config.NumberColumn("Rules", width="small"),
        },
        key="review_queue_table",
    )

    selected_indices = event.selection.rows if event and event.selection else []

    # ── Single case jump ──
    if len(selected_indices) == 1:
        single_pid = queue_df.iloc[selected_indices[0]]["payment_id"]
        if st.button(f"🔍 Open Case Detail for {single_pid}", key="btn_open_selected_case", type="primary"):
            set_selected_payment_id(single_pid)
            st.switch_page("pages/case_detail.py")

    # ── Bulk Actions ──
    if selected_indices:
        st.divider()
        st.markdown(f"##### ⚡ Bulk Decisioning — {len(selected_indices)} case{'s' if len(selected_indices) != 1 else ''} selected")

        bulk_col1, bulk_col2, bulk_col3 = st.columns([1, 1, 2])
        with bulk_col1:
            bulk_dec = st.selectbox("Decision", options=config.DECISION_STATUSES, key="bulk_decision_select")
        with bulk_col2:
            bulk_reviewer = st.text_input("Reviewer ID", value="analyst_ops", key="bulk_reviewer_name")
        with bulk_col3:
            bulk_note = st.text_input("Audit Note", placeholder="Reasoning for bulk decision...", key="bulk_audit_note")

        if st.button("✅ Apply Bulk Decision", type="primary", key="btn_submit_bulk_decision"):
            selected_pids = [queue_df.iloc[i]["payment_id"] for i in selected_indices]
            updated_c = store.save_bulk_decisions(
                payment_ids=selected_pids, decision=bulk_dec,
                reviewer=bulk_reviewer, note=bulk_note,
            )
            st.cache_data.clear()
            st.success(f"Successfully recorded '{bulk_dec}' for {updated_c} payments!")
            st.rerun()

    # ── CSV Download ──
    st.divider()
    csv_bytes = queue_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="📥 Download Queue as CSV",
        data=csv_bytes, file_name="review_queue_export.csv",
        mime="text/csv", key="btn_download_queue",
    )


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
