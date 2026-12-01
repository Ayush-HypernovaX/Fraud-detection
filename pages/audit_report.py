"""
Audit report generation and export page.

Reads: System-wide summary measures and top queue findings via report builder.
Returns: Comprehensive markdown audit report and export download links.
"""

import streamlit as st
from pipeline import report
from ui import components


def render() -> None:
    """Render the Governance Audit Report page."""
    st.title("📋 System Audit & Investigation Report")
    st.caption("Consolidated compliance report documenting scope, measures, findings, and reviewer decisions.")

    try:
        md_text, html_text = report.build_audit_report()
    except Exception as e:
        components.render_empty_state(f"Error generating audit report: {e}")
        return

    # ── Export buttons ──
    st.markdown(
        """<div style="background:linear-gradient(135deg,#EFF6FF,#F0F9FF);border:1px solid #BFDBFE;
        border-radius:10px;padding:14px 20px;margin-bottom:16px;">
            <strong style="color:#1E3A8A;">📄 Report generated from live database state.</strong>
            <span style="color:#3B82F6;font-size:0.88rem;"> Download as Markdown or standalone HTML below.</span>
        </div>""",
        unsafe_allow_html=True,
    )

    dl_col1, dl_col2, _ = st.columns([1, 1, 2])
    with dl_col1:
        st.download_button(
            label="📄 Download Markdown",
            data=md_text.encode("utf-8"),
            file_name="payment_anomaly_audit_report.md",
            mime="text/markdown",
            key="btn_download_report_md",
            width="stretch",
        )
    with dl_col2:
        st.download_button(
            label="🌐 Download HTML",
            data=html_text.encode("utf-8"),
            file_name="payment_anomaly_audit_report.html",
            mime="text/html",
            key="btn_download_report_html",
            width="stretch",
        )

    st.divider()

    # ── Rendered Report ──
    st.markdown(md_text)


from streamlit.runtime import exists

if __name__ == "__main__" or exists():
    render()
