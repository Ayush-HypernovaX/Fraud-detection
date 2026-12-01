"""
Main application entry point for the Transaction Anomaly & Refund Investigation System.

Reads: Streamlit configuration and multipage routing.
Returns: Multipage navigation shell with global sidebar filters.
"""

import threading
import streamlit as st
from ui.state import init_session_state
from ui.styles import get_custom_css
from ui.filters import render_sidebar

# Configure page shell
st.set_page_config(
    page_title="SentinelPay · Transaction Anomaly Monitor",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Apply global styles
st.markdown(get_custom_css(), unsafe_allow_html=True)

# Initialize global state
init_session_state()

# Try importing store and pipeline runner for sidebar controls if available
try:
    from pipeline import store
except ImportError:
    store = None

try:
    from pipeline.run_pipeline import run_pipeline
except ImportError:
    run_pipeline = None


@st.cache_resource
def _get_init_lock() -> threading.Lock:
    """Single-process lock preventing concurrent cold-start SQLite seeding races."""
    return threading.Lock()


# Auto-seed synthetic transaction database on first launch (safe for Streamlit Cloud)
if store is not None and run_pipeline is not None:
    with _get_init_lock():
        try:
            if not store.get_latest_run():
                with st.spinner("Initializing transaction database for first launch..."):
                    run_pipeline(seed=42)
        except Exception as exc:
            st.error(f"Database initialization failed: {exc}")

# Render global sidebar
render_sidebar(store_module=store, pipeline_runner=run_pipeline)

# Navigation registry with grouping
pages = {
    "Monitor": [
        st.Page("pages/overview.py", title="Overview", icon="📊", url_path="overview", default=True),
        st.Page("pages/merchants_devices.py", title="Merchants & Devices", icon="🏪", url_path="merchants"),
    ],
    "Investigate": [
        st.Page("pages/review_queue.py", title="Review Queue", icon="🔍", url_path="queue"),
        st.Page("pages/case_detail.py", title="Case Detail", icon="📁", url_path="case"),
        st.Page("pages/ledger.py", title="Ledger", icon="📑", url_path="ledger"),
    ],
    "Governance": [
        st.Page("pages/data_quality.py", title="Data Quality", icon="🧹", url_path="data-quality"),
        st.Page("pages/audit_report.py", title="Audit Report", icon="📋", url_path="audit-report"),
    ],
}

# Run navigation
current_page = st.navigation(pages)
current_page.run()
