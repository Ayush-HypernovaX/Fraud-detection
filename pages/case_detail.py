"""
Case detail page for deep inspection of individual payments.

Reads: Comprehensive event lifecycle, raw rows, context, and history via store.
Returns: Timeline visualization, audit records, and reviewer decision form.
"""

import streamlit as st
import config
from pipeline import store
from ui import components, charts
from ui.state import get_selected_payment_id, set_selected_payment_id


def render() -> None:
    """Render the Case Detail deep investigation page."""
    st.title("📁 Case Investigation & Evidence")
    st.caption("Complete lifecycle trace, explainable rule evidence, raw audit rows, and reviewer decision history.")

    # ── Search / Case Switcher ──
    col_s1, col_s2 = st.columns([3, 1])
    with col_s1:
        search_pid = st.text_input(
            "🔎 Enter Payment ID:",
            value=get_selected_payment_id() or "",
            placeholder="e.g. PAY_000001",
            key="case_search_input",
        )
    with col_s2:
        st.write("")  # align vertically
        if st.button("Load Case", key="btn_load_case", type="primary"):
            if search_pid.strip():
                set_selected_payment_id(search_pid.strip().upper())
                st.rerun()

    active_pid = get_selected_payment_id()
    if not active_pid:
        components.render_empty_state("No payment selected. Choose a case from the Review Queue or Ledger.")
        return

    case_data = store.get_case(active_pid)
    l_rec = case_data.get("ledger")
    if not l_rec:
        components.render_empty_state(f"Payment ID '{active_pid}' not found in reconciled ledger.")
        return

    # ── Header Strip ──
    findings_df = case_data["findings"]
    total_pts = findings_df["points"].sum() if not findings_df.empty else 0
    risk_score = min(100, int(total_pts))

    def get_band(sc: int) -> str:
        for band, cut in config.SEVERITY_BANDS:
            if sc >= cut:
                return band
        return "ROUTINE"

    sev = get_band(risk_score)
    exp_paise = int(findings_df["exposure_minor"].max()) if not findings_df.empty else 0

    st.divider()

    head_col1, head_col2, head_col3, head_col4 = st.columns([2, 1, 1, 2])
    with head_col1:
        st.markdown(f"### Case: `{active_pid}`")
        components.render_severity_badge(sev)
    with head_col2:
        components.render_kpi_card("Risk Score", str(risk_score), accent="red" if risk_score >= 70 else "amber" if risk_score >= 40 else "blue")
    with head_col3:
        components.render_kpi_card("Exposure", components.format_rupees(exp_paise), accent="red")
    with head_col4:
        exp_st = l_rec.get("expected_state")
        rep_st = l_rec.get("reported_status") or "MISSING"
        is_break = l_rec.get("status_mismatch") == 1
        css_cls = "status-mismatch" if is_break else "status-match"
        icon = "⚠️ STATUS CONTRADICTION" if is_break else "✅ STATUS MATCH"
        st.markdown(
            f"""<div style="padding:8px 0;">
                <strong>Expected:</strong> <code>{exp_st}</code><br>
                <strong>Reported:</strong> <code>{rep_st}</code><br>
                <span class="{css_cls}">{icon}</span>
            </div>""",
            unsafe_allow_html=True,
        )

    st.divider()

    # ── Why It Is Flagged ──
    st.markdown("##### 🚨 Why It Is Flagged")
    if findings_df.empty:
        st.success("✅ No anomaly rules fired on this payment — Routine Lifecycle.")
    else:
        if total_pts > 100:
            st.info(f"ℹ️ Total raw points ({total_pts}) capped at max score 100.")

        for _, f_row in findings_df.iterrows():
            pts_color = "#991B1B" if f_row["points"] >= 30 else "#EA580C" if f_row["points"] >= 20 else "#D97706"
            pts_bg = "#FEE2E2" if f_row["points"] >= 30 else "#FFEDD5" if f_row["points"] >= 20 else "#FEF3C7"
            border_color = pts_color
            st.markdown(
                f"""<div class="finding-card" style="border-left:4px solid {border_color};">
                    <div class="rule-header">
                        <span class="rule-name">[{f_row['rule_id']}] {f_row['rule_name']}</span>
                        <span class="rule-points" style="background:{pts_bg};color:{pts_color};">+{f_row['points']} PTS</span>
                    </div>
                    <div class="rule-explanation">{f_row['explanation']}</div>
                    <div class="rule-evidence"><strong>Evidence:</strong> <code>{f_row['evidence_json']}</code></div>
                </div>""",
                unsafe_allow_html=True,
            )

    st.divider()

    # ── Timeline ──
    st.markdown("##### ⏱️ Event & Refund Timeline")
    fig_tl = charts.fig_case_timeline(case_data["events"], case_data["refunds"])
    st.plotly_chart(fig_tl, use_container_width=True)

    st.divider()

    # ── Supporting Records ──
    st.markdown("##### 📄 Supporting Records & Audit Footprint")
    tab_events, tab_dropped, tab_refunds, tab_status = st.tabs([
        "🟢 Cleaned Events", "🔴 Dropped Duplicates", "🟡 Refund Records", "🔵 Status"
    ])

    with tab_events:
        df_ev = case_data["events"]
        if df_ev.empty:
            components.render_empty_state("No cleaned events found.")
        else:
            st.dataframe(df_ev, use_container_width=True, hide_index=True)

    with tab_dropped:
        df_dr = case_data["dropped_events"]
        if df_dr.empty:
            st.info("No duplicate events were dropped for this payment.")
        else:
            st.dataframe(df_dr, use_container_width=True, hide_index=True)

    with tab_refunds:
        df_rf = case_data["refunds"]
        if df_rf.empty:
            st.info("No refunds initiated on this payment.")
        else:
            st.dataframe(df_rf, use_container_width=True, hide_index=True)

    with tab_status:
        s_rec = case_data["status"]
        if not s_rec:
            st.warning("⚠️ No downstream status record found.")
        else:
            st.json(s_rec)

    st.divider()

    # ── Entity Context ──
    st.markdown("##### 👥 Entity Context & Connected History")

    ctx_col1, ctx_col2, ctx_col3 = st.columns(3)

    with ctx_col1:
        st.markdown("**Customer Profile**")
        cust = case_data.get("customer")
        if cust:
            st.markdown(f"`{cust['customer_id']}` · {cust['full_name']}")
            st.caption(f"📍 {cust['home_city']} · KYC: `{cust['kyc_tier']}`")
            if not case_data["customer_other"].empty:
                with st.expander(f"Other payments ({len(case_data['customer_other'])})"):
                    st.dataframe(case_data["customer_other"], hide_index=True, use_container_width=True)
        else:
            st.caption("Customer record not available.")

    with ctx_col2:
        st.markdown("**Merchant Profile**")
        merch = case_data.get("merchant")
        if merch:
            st.markdown(f"`{merch['merchant_id']}` · {merch['merchant_name']}")
            st.caption(f"🏷️ {merch['category']} · Risk: `{merch['risk_tier']}`")
            if not case_data["merchant_other"].empty:
                with st.expander(f"Other payments ({len(case_data['merchant_other'])})"):
                    st.dataframe(case_data["merchant_other"], hide_index=True, use_container_width=True)
        else:
            st.caption("Merchant record not available.")

    with ctx_col3:
        st.markdown("**Device Profile**")
        dev = case_data.get("device")
        if dev:
            st.markdown(f"`{dev['device_id']}`")
            st.caption(f"👤 {dev['distinct_customers_30d']} customers · ❌ {dev['failed_ratio_30d']*100:.1f}% fail · {dev['os']}/{dev['country']}")
            if not case_data["device_other"].empty:
                with st.expander(f"Other users ({len(case_data['device_other'])})"):
                    st.dataframe(case_data["device_other"], hide_index=True, use_container_width=True)
        else:
            st.caption("No device identifier associated.")

    st.divider()

    # ── Decision Form ──
    st.markdown("##### ⚖️ Investigator Decision")

    form_col1, form_col2 = st.columns([1, 1])

    with form_col1:
        with st.form("case_decision_form"):
            selected_decision = st.selectbox("Triage Decision", options=config.DECISION_STATUSES, key="case_form_decision")
            reviewer_name = st.text_input("Investigator", value="analyst_ops", key="case_form_reviewer")
            review_note = st.text_area("Audit Notes", placeholder="Detail your investigation findings...", key="case_form_note", height=100)
            submitted = st.form_submit_button("✅ Submit Decision", type="primary")

            if submitted:
                store.save_decision(
                    payment_id=active_pid, decision=selected_decision,
                    reviewer=reviewer_name, note=review_note,
                )
                st.cache_data.clear()
                st.success(f"Decision '{selected_decision}' submitted!")
                st.rerun()

    with form_col2:
        st.markdown("**Decision History**")
        df_dec = case_data["decisions"]
        if df_dec.empty:
            st.info("No review decisions recorded yet.")
        else:
            st.dataframe(
                df_dec[["id", "decision", "reviewer", "decided_at", "note"]],
                use_container_width=True, hide_index=True,
            )


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
