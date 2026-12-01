"""
Summary measures M1-M8 and automated analytical narrative generator.

Reads: SQLite database or ledger/findings/runs tables.
Returns: Comprehensive metrics dictionary and dynamically generated interpretation paragraph.
"""

from pathlib import Path
from typing import Dict, Any, Optional
import json
import pandas as pd

import config
from pipeline.store import get_connection, get_latest_run


def compute_summary_measures(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Compute summary measures M1 through M8 from the SQLite database.
    
    Returns: Dictionary of metric values, definitions, and breakdowns.
    """
    conn = get_connection(db_path)

    # Total payments with events
    tot_payments = conn.execute("SELECT COUNT(*) AS c FROM ledger;").fetchone()["c"]
    if tot_payments == 0:
        conn.close()
        return {}

    # M1: Reconciliation break rate
    # payments with at least one of {status_mismatch, status_missing, settled_mismatch, capture_count>=2, over_refund, refund_without_capture} / total payments
    break_count = conn.execute("""
    SELECT COUNT(*) AS c FROM ledger
    WHERE status_mismatch = 1
       OR status_missing = 1
       OR settled_mismatch = 1
       OR capture_count >= 2
       OR over_refund_minor > 0
       OR refund_without_capture_minor > 0;
    """).fetchone()["c"]
    m1_break_rate = (break_count / tot_payments) if tot_payments > 0 else 0.0

    # M2: Money at risk (₹)
    # sum of per-payment exposure for queue payments with score >= 20
    m2_exposure_minor = conn.execute("""
    SELECT COALESCE(SUM(exposure_minor), 0) AS total_risk
    FROM review_queue
    WHERE risk_score >= ?;
    """, (config.QUEUE_DEFAULT_MIN_SCORE,)).fetchone()["total_risk"]
    m2_money_at_risk_rupees = m2_exposure_minor / 100.0

    # M3: Retry success rate
    # payments with fail_count >= 1 and capture_count >= 1 / payments with fail_count >= 1
    fail_payments = conn.execute("SELECT COUNT(*) AS c FROM ledger WHERE fail_count >= 1;").fetchone()["c"]
    retry_success_payments = conn.execute("SELECT COUNT(*) AS c FROM ledger WHERE fail_count >= 1 AND capture_count >= 1;").fetchone()["c"]
    m3_retry_success_rate = (retry_success_payments / fail_payments) if fail_payments > 0 else 0.0

    # M4: Refund rate (value), overall and per merchant
    tot_captured_minor = conn.execute("SELECT COALESCE(SUM(captured_minor), 0) AS c FROM ledger;").fetchone()["c"]
    tot_refunded_minor = conn.execute("SELECT COALESCE(SUM(refunded_minor), 0) AS c FROM ledger;").fetchone()["c"]
    m4_overall_refund_rate = (tot_refunded_minor / tot_captured_minor) if tot_captured_minor > 0 else 0.0

    merchant_rates_df = pd.read_sql_query("""
    SELECT m.merchant_id, m.merchant_name,
           SUM(l.captured_minor) AS captured_minor,
           SUM(l.refunded_minor) AS refunded_minor
    FROM dim_merchants m
    JOIN ledger l ON m.merchant_id = l.merchant_id
    GROUP BY m.merchant_id
    HAVING captured_minor > 0;
    """, conn)
    merchant_rates_df["refund_rate"] = merchant_rates_df["refunded_minor"] / merchant_rates_df["captured_minor"]
    merchant_rates_map = dict(zip(merchant_rates_df["merchant_name"], merchant_rates_df["refund_rate"]))

    # M5: Partial-refund share
    # payments in PARTIALLY_REFUNDED / payments with any completed refund
    part_refund_count = conn.execute("SELECT COUNT(*) AS c FROM ledger WHERE expected_state = 'PARTIALLY_REFUNDED';").fetchone()["c"]
    any_refund_count = conn.execute("SELECT COUNT(*) AS c FROM ledger WHERE refunded_minor > 0;").fetchone()["c"]
    m5_partial_refund_share = (part_refund_count / any_refund_count) if any_refund_count > 0 else 0.0

    # M6: Duplicate noise removed
    # count of L1 + L2 drops, and % of raw event rows
    run = get_latest_run(db_path)
    raw_tx_rows = 1
    l1_drops = 0
    l2_drops = 0
    if run:
        raw_map = json.loads(run.get("raw_rows_json", "{}"))
        tx_stats = raw_map.get("transactions", {})
        raw_tx_rows = tx_stats.get("raw", 1)
        l1_drops = tx_stats.get("l1_drops", 0)
        l2_drops = tx_stats.get("l2_drops", 0)

    m6_total_dupes = l1_drops + l2_drops
    m6_dupe_pct = (m6_total_dupes / raw_tx_rows * 100.0) if raw_tx_rows > 0 else 0.0

    # M7: Review load & reviewed progress
    # queue size at default threshold, with counts by severity
    queue_records = conn.execute("SELECT payment_id, risk_score FROM review_queue WHERE risk_score >= ?;", (config.QUEUE_DEFAULT_MIN_SCORE,)).fetchall()
    m7_queue_size = len(queue_records)
    severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for r in queue_records:
        sc = r["risk_score"]
        if sc >= 70:
            severity_counts["CRITICAL"] += 1
        elif sc >= 40:
            severity_counts["HIGH"] += 1
        elif sc >= 20:
            severity_counts["MEDIUM"] += 1
        else:
            severity_counts["LOW"] += 1

    m8_reviewed_count = conn.execute("""
    SELECT COUNT(DISTINCT d.payment_id) AS c
    FROM review_decisions d
    JOIN review_queue q ON d.payment_id = q.payment_id
    WHERE q.risk_score >= ?;
    """, (config.QUEUE_DEFAULT_MIN_SCORE,)).fetchone()["c"]

    # Financial volumes
    tot_captured_rupees = tot_captured_minor / 100.0
    tot_net_rupees = (tot_captured_minor - tot_refunded_minor) / 100.0

    # Top merchants by money at risk
    top_merchants_df = pd.read_sql_query("""
    SELECT m.merchant_name, COALESCE(SUM(q.exposure_minor), 0) / 100.0 AS exposure_rupees
    FROM dim_merchants m
    JOIN ledger l ON m.merchant_id = l.merchant_id
    JOIN review_queue q ON l.payment_id = q.payment_id
    WHERE q.risk_score >= ?
    GROUP BY m.merchant_id
    ORDER BY exposure_rupees DESC
    LIMIT 3;
    """, conn, params=(config.QUEUE_DEFAULT_MIN_SCORE,))
    top_merchants_list = top_merchants_df.to_dict(orient="records")

    # Dominant rules in queue
    top_rules_df = pd.read_sql_query("""
    SELECT f.rule_name, COUNT(*) AS count
    FROM findings f
    JOIN review_queue q ON f.payment_id = q.payment_id
    WHERE q.risk_score >= ?
    GROUP BY f.rule_name
    ORDER BY count DESC
    LIMIT 3;
    """, conn, params=(config.QUEUE_DEFAULT_MIN_SCORE,))
    top_rules_list = top_rules_df.to_dict(orient="records")

    # M8: Detection quality (precision & recall vs anomaly_truth.csv)
    m8_quality = {}
    truth_file = config.RAW_DIR / "anomaly_truth.csv"
    if truth_file.exists():
        try:
            truth_df = pd.read_csv(truth_file)
            truth_pids = set(truth_df["payment_id"].dropna().unique())
            queue_pids = set(pd.read_sql_query(
                "SELECT payment_id FROM review_queue WHERE risk_score >= ?;",
                conn, params=(config.QUEUE_DEFAULT_MIN_SCORE,)
            )["payment_id"].unique())

            tp = len(queue_pids.intersection(truth_pids))
            fp = len(queue_pids - truth_pids)
            fn = len(truth_pids - queue_pids)

            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0

            # Per-anomaly type recall
            per_type_recall = {}
            for atype, grp in truth_df.groupby("anomaly_type"):
                type_pids = set(grp["payment_id"].unique())
                detected = len(type_pids.intersection(queue_pids))
                rec = detected / len(type_pids) if len(type_pids) > 0 else 0.0
                per_type_recall[atype] = {
                    "count": len(type_pids),
                    "detected": detected,
                    "recall": rec
                }

            m8_quality = {
                "overall_precision": precision,
                "overall_recall": recall,
                "true_positives": tp,
                "false_positives": fp,
                "false_negatives": fn,
                "per_type_recall": per_type_recall
            }
        except Exception:
            m8_quality = {}

    conn.close()

    return {
        "total_payments": tot_payments,
        "total_captured_rupees": tot_captured_rupees,
        "total_net_rupees": tot_net_rupees,
        "M1_break_rate": m1_break_rate,
        "M1_break_count": break_count,
        "M2_money_at_risk_rupees": m2_money_at_risk_rupees,
        "M3_retry_success_rate": m3_retry_success_rate,
        "M3_retry_success_payments": retry_success_payments,
        "M3_total_failed_payments": fail_payments,
        "M4_overall_refund_rate": m4_overall_refund_rate,
        "M4_merchant_rates": merchant_rates_map,
        "M5_partial_refund_share": m5_partial_refund_share,
        "M6_duplicate_noise_count": m6_total_dupes,
        "M6_duplicate_noise_pct": m6_dupe_pct,
        "M7_queue_size": m7_queue_size,
        "M7_severity_counts": severity_counts,
        "M8_reviewed_count": m8_reviewed_count,
        "M8_quality": m8_quality,
        "top_merchants": top_merchants_list,
        "top_rules": top_rules_list,
    }


def generate_interpretation(measures: Dict[str, Any]) -> str:
    """
    Generate the required short analytical interpretation paragraph (4 to 8 sentences)
    using computed dynamic metrics.
    """
    if not measures:
        return "Insufficient transaction records to generate executive interpretation."

    break_rate_pct = measures.get("M1_break_rate", 0.0) * 100
    risk_rupees = measures.get("M2_money_at_risk_rupees", 0.0)
    retry_succ_pct = measures.get("M3_retry_success_rate", 0.0) * 100
    dupe_count = measures.get("M6_duplicate_noise_count", 0)
    dupe_pct = measures.get("M6_duplicate_noise_pct", 0.0)
    partial_share_pct = measures.get("M5_partial_refund_share", 0.0) * 100
    queue_size = measures.get("M7_queue_size", 0)

    top_merch = measures.get("top_merchants", [])
    top_merch_str = ", ".join([f"{m['merchant_name']} (₹{m['exposure_rupees']:,.2f})" for m in top_merch]) if top_merch else "N/A"

    top_rules = measures.get("top_rules", [])
    top_rules_str = ", ".join([f"{r['rule_name']} ({r['count']})" for r in top_rules]) if top_rules else "N/A"

    paragraph = (
        f"During this monitoring period, the platform processed {measures.get('total_payments', 0):,} payments "
        f"with a reconciliation break rate of {break_rate_pct:.1f}% ({measures.get('M1_break_count', 0):,} payments requiring attention). "
        f"Direct financial exposure identified across all flagged transactions totals ₹{risk_rupees:,.2f}, "
        f"with money at risk concentrating heavily within top merchants: {top_merch_str}. "
        f"Crucially, automated cleaning successfully filtered {dupe_count:,} duplicate and idempotent events ({dupe_pct:.1f}% of raw traffic), "
        f"while {retry_succ_pct:.1f}% of payments that initially failed were resolved through routine retries rather than fraud. "
        f"Legitimate customer accommodations also accounted for {partial_share_pct:.1f}% of refunded volume under partial settlements. "
        f"The prioritized manual review queue currently contains {queue_size:,} cases (risk score ≥ {config.QUEUE_DEFAULT_MIN_SCORE}), "
        f"with investigative volume dominated by {top_rules_str}."
    )
    return paragraph
