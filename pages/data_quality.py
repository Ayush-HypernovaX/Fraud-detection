"""
Data quality governance and ingestion health page.

Reads: dq_log, orphans, and system invariant validation checks via store.
Returns: Cleaning waterfall charts, log tables, and invariant status badges.
"""

import streamlit as st
from pipeline import store
from ui import components, charts


def render() -> None:
    """Render the Data Quality and Ingestion Health page."""
    st.title("🧹 Data Quality & Ingestion Health")
    st.caption("Verification of data cleaning, deduplication drops, orphans, and runtime integrity invariants.")

    # ── Invariants Panel ──
    st.markdown("##### System Integrity Invariants")

    invariants = store.check_invariants()
    passed = sum(1 for inv in invariants if inv["status"] == "PASS")
    total = len(invariants)
    all_passed = passed == total

    # Summary strip
    i1, i2 = st.columns([1, 3])
    with i1:
        accent = "green" if all_passed else "red"
        components.render_kpi_card("Invariants", f"{passed}/{total} PASS", accent=accent)
    with i2:
        pct = (passed / total * 100) if total > 0 else 0
        bar_color = "#10B981" if all_passed else "#EF4444"
        components.render_progress_bar(pct, color=bar_color, label=f"{'All verified ✅' if all_passed else '⚠️ Failures detected'}")

    st.write("")

    # Detail cards in 2 columns
    inv_cols = st.columns(2)
    for idx, inv in enumerate(invariants):
        col = inv_cols[idx % 2]
        is_pass = inv["status"] == "PASS"
        badge_color = "#16A34A" if is_pass else "#DC2626"
        badge_bg = "#F0FDF4" if is_pass else "#FEF2F2"
        border_color = "#BBF7D0" if is_pass else "#FECACA"
        symbol = "✅" if is_pass else "❌"
        with col:
            st.markdown(
                f"""<div style="background:{badge_bg};border:1px solid {border_color};border-radius:8px;padding:10px 14px;margin-bottom:8px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <strong>{symbol} Inv {inv['id']}: {inv['name']}</strong>
                        <span style="color:{badge_color};font-weight:700;font-size:0.85rem;">{inv['status']}</span>
                    </div>
                    <small style="color:#64748B;">{inv['detail']}</small>
                </div>""",
                unsafe_allow_html=True,
            )

    st.divider()

    # ── Waterfall ──
    st.markdown("##### 📊 Row Conservation Waterfall")
    st.caption("Proving: raw rows = kept + duplicates + rejected + orphans.")

    df_waterfall = store.get_waterfall_stats()
    if df_waterfall.empty:
        components.render_empty_state("No ingestion statistics available.")
    else:
        st.plotly_chart(charts.fig_data_waterfall(df_waterfall), use_container_width=True)
        with st.expander("View raw waterfall data"):
            st.dataframe(df_waterfall, use_container_width=True, hide_index=True)

    st.divider()

    # ── Audit Logs & Orphans ──
    st.markdown("##### 📋 Audit Logs & Disconnected Orphans")

    tab_dq, tab_orphans, tab_dropped = st.tabs([
        "🔧 DQ Log Actions", "🔗 Unlinked Orphans", "🗑️ Duplicate Drops"
    ])

    dq_summary = store.get_dq_summary()

    with tab_dq:
        df_dq = dq_summary["dq_log"]
        if df_dq.empty:
            components.render_empty_state("No actions recorded in dq_log.")
        else:
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                action_filter = st.multiselect("Filter by Action:", options=df_dq["action"].unique().tolist(), key="dq_action_filter")
            with col_f2:
                rule_filter = st.multiselect("Filter by Rule:", options=df_dq["rule"].unique().tolist(), key="dq_rule_filter")

            filtered_dq = df_dq
            if action_filter:
                filtered_dq = filtered_dq[filtered_dq["action"].isin(action_filter)]
            if rule_filter:
                filtered_dq = filtered_dq[filtered_dq["rule"].isin(rule_filter)]

            st.dataframe(filtered_dq, use_container_width=True, hide_index=True)

    with tab_orphans:
        df_orphans = dq_summary["orphans"]
        if df_orphans.empty:
            st.success("No disconnected orphan records detected. ✅")
        else:
            st.warning(f"⚠️ {len(df_orphans)} orphan records — references to payment IDs absent from transactions.")
            st.dataframe(df_orphans, use_container_width=True, hide_index=True)

    with tab_dropped:
        df_dr = dq_summary["events_dropped"]
        if df_dr.empty:
            components.render_empty_state("No events dropped as duplicates.")
        else:
            st.dataframe(df_dr, use_container_width=True, hide_index=True)


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
