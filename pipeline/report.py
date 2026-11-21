"""
Audit report builder generating self-contained Markdown and HTML audit documentation.

Reads: Summary measures, database statistics, and top queue findings via store.
Returns: Formatted Markdown string and standalone HTML report.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple, Optional
import json
import pandas as pd

import config
from pipeline.store import (
    get_connection,
    get_latest_run,
    get_queue,
)
from pipeline.measures import compute_summary_measures, generate_interpretation
from ui.components import format_rupees


def build_audit_report(db_path: Optional[Path] = None) -> Tuple[str, str]:
    """
    Generate comprehensive audit report in both Markdown and self-contained HTML formats.
    
    Returns: (markdown_text, html_text)
    """
    measures = compute_summary_measures(db_path=db_path)
    interpretation = generate_interpretation(measures)
    run = get_latest_run(db_path=db_path) or {}
    conn = get_connection(db_path=db_path)

    now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    run_id = run.get("run_id", "N/A")
    seed = run.get("seed", config.SEED_DEFAULT)

    tot_payments = measures.get("total_payments", 0)
    raw_events_count = 0
    kept_events_count = 0
    if run:
        raw_map = json.loads(run.get("raw_rows_json", "{}"))
        raw_events_count = raw_map.get("transactions", {}).get("raw", 0)
        kept_map = json.loads(run.get("kept_rows_json", "{}"))
        kept_events_count = kept_map.get("events", 0)

    # 1. Summary measures table
    m1_pct = measures.get("M1_break_rate", 0.0) * 100
    m2_amt = format_rupees(int(measures.get("M2_money_at_risk_rupees", 0.0) * 100))
    m3_pct = measures.get("M3_retry_success_rate", 0.0) * 100
    m4_pct = measures.get("M4_overall_refund_rate", 0.0) * 100
    m5_pct = measures.get("M5_partial_refund_share", 0.0) * 100
    m6_str = f"{measures.get('M6_duplicate_noise_count', 0):,} ({measures.get('M6_duplicate_noise_pct', 0.0):.1f}%)"
    m7_str = f"{measures.get('M7_queue_size', 0):,} (Critical: {measures.get('M7_severity_counts', {}).get('CRITICAL', 0)}, High: {measures.get('M7_severity_counts', {}).get('HIGH', 0)})"

    measures_table_md = f"""| Measure | Metric Name | Value | Definition |
|---|---|---|---|
| **M1** | Reconciliation break rate | **{m1_pct:.2f}%** | Payments with at least one lifecycle break / total payments with events |
| **M2** | Money at risk | **{m2_amt}** | Sum of non-overlapping per-payment exposure for review queue items (score ≥ 20) |
| **M3** | Retry success rate | **{m3_pct:.2f}%** | Payments with initial fail and subsequent capture / total payments with failures |
| **M4** | Overall refund rate (value) | **{m4_pct:.2f}%** | Sum of completed refunds / sum of captured value |
| **M5** | Partial-refund share | **{m5_pct:.2f}%** | Payments in PARTIALLY_REFUNDED / payments with any completed refund |
| **M6** | Duplicate noise removed | **{m6_str}** | Count of L1 exact and L2 idempotent dropped events (% of raw events) |
| **M7** | Review load | **{m7_str}** | Queue size at default threshold (score ≥ 20) with counts by severity |
"""

    # 2. Data quality actions
    dq_counts = conn.execute("""
    SELECT rule, action, COUNT(*) AS count
    FROM dq_log
    GROUP BY rule, action
    ORDER BY count DESC;
    """).fetchall()

    dq_table_md = "| Rule Code | Action | Records Impacted |\n|---|---|---|\n"
    for r in dq_counts:
        dq_table_md += f"| `{r['rule']}` | {r['action']} | {r['count']:,} |\n"

    # 3. Reconciliation results
    state_dist = conn.execute("""
    SELECT expected_state, COUNT(*) AS count
    FROM ledger
    GROUP BY expected_state
    ORDER BY count DESC;
    """).fetchall()

    recon_table_md = "| Expected Lifecycle State | Payment Count |\n|---|---|\n"
    for s in state_dist:
        recon_table_md += f"| **{s['expected_state']}** | {s['count']:,} |\n"

    # 4. Review Queue (top 20)
    top20_df = get_queue(min_score=1, limit=20, db_path=db_path)
    queue_table_md = "| Rank | Payment ID | Risk Score | Severity | Exposure (₹) | Rules Fired |\n|---|---|---|---|---|---|\n"
    if not top20_df.empty:
        for _, qrow in top20_df.head(20).iterrows():
            exp_str = format_rupees(qrow["exposure_minor"])
            queue_table_md += f"| {qrow['rank']} | `{qrow['payment_id']}` | {qrow['risk_score']} | **{qrow['severity']}** | {exp_str} | {qrow['rule_names']} |\n"

    # 5. Review decisions to date
    decisions_df = pd.read_sql_query("SELECT * FROM review_decisions ORDER BY id DESC LIMIT 20;", conn)
    decisions_table_md = "| ID | Payment ID | Decision | Reviewer | Timestamp | Note |\n|---|---|---|---|---|---|\n"
    if not decisions_df.empty:
        for _, drow in decisions_df.iterrows():
            decisions_table_md += f"| {drow['id']} | `{drow['payment_id']}` | **{drow['decision']}** | {drow['reviewer']} | {drow['decided_at']} | {drow['note']} |\n"
    else:
        decisions_table_md += "| - | - | *No investigator decisions recorded yet* | - | - | - |\n"

    conn.close()

    # Rule catalogue table
    rules_table_md = "| ID | Rule Name | Points | Condition | Exposure Formula |\n|---|---|---|---|---|\n"
    for rid, rname in config.RULE_NAMES.items():
        pts = config.POINTS.get(rid, 0)
        cond = config.RULE_CONDITIONS.get(rid, "N/A")
        rules_table_md += f"| **{rid}** | `{rname}` | {pts} | {cond} | Defined in spec |\n"

    # Assemble Markdown Report
    md_content = f"""# Payment Anomaly & Refund Audit Report

**Generated:** {now_ts} | **Pipeline Run ID:** `{run_id}` | **Random Seed:** `{seed}`  
**Scope Window:** {config.DATA_START} to {config.DATA_END}  
**Transaction Volume:** {tot_payments:,} payments | {raw_events_count:,} raw events ingested → {kept_events_count:,} canonical events  

---

## 1. Executive Summary
{interpretation}

---

## 2. Summary Measures
{measures_table_md}

---

## 3. Data Quality & Cleaning Actions
Summary of automated sanitization, standardisation, and deduplication actions logged during ingestion:
{dq_table_md}

---

## 4. Lifecycle Reconciliation Results
Authoritative state classification across the transaction portfolio:
{recon_table_md}

---

## 5. Prioritized Review Queue (Top 20 Cases)
{queue_table_md}

---

## 6. Investigator Decisions Audit Trail
Recent investigator audit actions and triage notes recorded in `review_decisions`:
{decisions_table_md}

---

## 7. Anomaly Rule Catalogue
{rules_table_md}

---

## 8. Limitations & Scope Boundary
1. **Synthetic Data Simulation:** All customer, merchant, and transaction records are generated programmatically; real payment network anomalies may present additional edge cases not captured here.
2. **Deterministic Rules:** This system operates via deterministic, fully explainable rule scoring rather than black-box statistical learning models.
3. **Threshold Sensitivity:** Operational thresholds (such as the 5-minute double charge window and 4-attempt retry storms) are defined centrally in `config.py` and require calibration against live production data.
4. **Single Currency:** Financial values are strictly denominated in Indian Rupees (INR) represented in integer paise minor units.
"""

    # Assemble HTML Report
    html_body = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Payment Anomaly & Refund Audit Report</title>
<style>
body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    line-height: 1.6;
    color: #0F172A;
    background-color: #F8FAFC;
    margin: 0;
    padding: 30px;
}}
.container {{
    max-width: 1000px;
    margin: 0 auto;
    background: #FFFFFF;
    padding: 40px;
    border-radius: 8px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    border: 1px solid #E2E8F0;
}}
h1 {{ color: #1E3A8A; border-bottom: 2px solid #E2E8F0; padding-bottom: 12px; }}
h2 {{ color: #1E3A8A; margin-top: 32px; border-bottom: 1px solid #E2E8F0; padding-bottom: 6px; }}
table {{
    width: 100%;
    border-collapse: collapse;
    margin: 16px 0;
    font-size: 0.9rem;
}}
th, td {{
    padding: 10px 14px;
    border: 1px solid #E2E8F0;
    text-align: left;
}}
th {{
    background-color: #F1F5F9;
    font-weight: 600;
}}
.badge {{
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 0.75rem;
    font-weight: 700;
}}
.badge-critical {{ background: #FEE2E2; color: #991B1B; }}
.badge-high {{ background: #FFEDD5; color: #EA580C; }}
.badge-medium {{ background: #FEF3C7; color: #D97706; }}
.badge-low {{ background: #E2E8F0; color: #475569; }}
.meta-strip {{
    background: #EFF6FF;
    border-left: 4px solid #3B82F6;
    padding: 12px 16px;
    margin: 16px 0 24px 0;
    border-radius: 4px;
    font-size: 0.9rem;
}}
</style>
</head>
<body>
<div class="container">
<h1>Payment Anomaly & Refund Audit Report</h1>
<div class="meta-strip">
<strong>Generated:</strong> {now_ts} | <strong>Run ID:</strong> {run_id} | <strong>Seed:</strong> {seed}<br>
<strong>Scope:</strong> {config.DATA_START} to {config.DATA_END} ({tot_payments:,} payments)
</div>

<h2>1. Executive Summary</h2>
<p>{interpretation}</p>

<h2>2. Summary Measures</h2>
<table>
<tr><th>Measure</th><th>Metric Name</th><th>Value</th><th>Definition</th></tr>
<tr><td><strong>M1</strong></td><td>Reconciliation break rate</td><td><strong>{m1_pct:.2f}%</strong></td><td>Payments with at least one lifecycle break / total payments with events</td></tr>
<tr><td><strong>M2</strong></td><td>Money at risk</td><td><strong>{m2_amt}</strong></td><td>Sum of non-overlapping per-payment exposure for review queue items (score ≥ 20)</td></tr>
<tr><td><strong>M3</strong></td><td>Retry success rate</td><td><strong>{m3_pct:.2f}%</strong></td><td>Payments with initial fail and subsequent capture / total payments with failures</td></tr>
<tr><td><strong>M4</strong></td><td>Overall refund rate (value)</td><td><strong>{m4_pct:.2f}%</strong></td><td>Sum of completed refunds / sum of captured value</td></tr>
<tr><td><strong>M5</strong></td><td>Partial-refund share</td><td><strong>{m5_pct:.2f}%</strong></td><td>Payments in PARTIALLY_REFUNDED / payments with any completed refund</td></tr>
<tr><td><strong>M6</strong></td><td>Duplicate noise removed</td><td><strong>{m6_str}</strong></td><td>Count of L1 exact and L2 idempotent dropped events (% of raw events)</td></tr>
<tr><td><strong>M7</strong></td><td>Review load</td><td><strong>{m7_str}</strong></td><td>Queue size at default threshold (score ≥ 20) with counts by severity</td></tr>
</table>

<h2>3. Data Quality & Cleaning Actions</h2>
<table>
<tr><th>Rule Code</th><th>Action</th><th>Records Impacted</th></tr>
"""
    for r in dq_counts:
        html_body += f"<tr><td><code>{r['rule']}</code></td><td>{r['action']}</td><td>{r['count']:,}</td></tr>\n"

    html_body += """</table>

<h2>4. Lifecycle Reconciliation Results</h2>
<table>
<tr><th>Expected Lifecycle State</th><th>Payment Count</th></tr>
"""
    for s in state_dist:
        html_body += f"<tr><td><strong>{s['expected_state']}</strong></td><td>{s['count']:,}</td></tr>\n"

    html_body += """</table>

<h2>5. Prioritized Review Queue (Top 20 Cases)</h2>
<table>
<tr><th>Rank</th><th>Payment ID</th><th>Risk Score</th><th>Severity</th><th>Exposure (₹)</th><th>Rules Fired</th></tr>
"""
    if not top20_df.empty:
        for _, qrow in top20_df.head(20).iterrows():
            sev_class = f"badge-{qrow['severity'].lower()}"
            exp_str = format_rupees(qrow["exposure_minor"])
            html_body += f"<tr><td>{qrow['rank']}</td><td><code>{qrow['payment_id']}</code></td><td>{qrow['risk_score']}</td><td><span class='badge {sev_class}'>{qrow['severity']}</span></td><td>{exp_str}</td><td>{qrow['rule_names']}</td></tr>\n"

    html_body += """</table>

<h2>6. Method and Rule Catalogue</h2>
<table>
<tr><th>ID</th><th>Rule Name</th><th>Points</th><th>Condition</th></tr>
"""
    for rid, rname in config.RULE_NAMES.items():
        pts = config.POINTS.get(rid, 0)
        cond = config.RULE_CONDITIONS.get(rid, "N/A")
        html_body += f"<tr><td><strong>{rid}</strong></td><td><code>{rname}</code></td><td>{pts}</td><td>{cond}</td></tr>\n"

    html_body += """</table>

<h2>7. Limitations & Scope Boundary</h2>
<ul>
<li><strong>Synthetic Data Simulation:</strong> All customer, merchant, and transaction records are synthesized locally.</li>
<li><strong>Deterministic Rules:</strong> Operates via explainable rule scoring rather than black-box models.</li>
<li><strong>Threshold Sensitivity:</strong> Thresholds configured in <code>config.py</code> require tuning on real transaction flow.</li>
<li><strong>Single Currency:</strong> Financial amounts strictly denominated in Indian Rupees (paise minor units).</li>
</ul>
</div>
</body>
</html>
"""

    return md_content, html_body
