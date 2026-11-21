"""
End-to-end acceptance tests.

Reads: Generated synthetic datasets and anomaly truth.
Returns: Pytest assertions covering Section 13.3 acceptance requirements.
"""

import time
import pandas as pd
import pytest

import config
from pipeline.run_pipeline import run_pipeline
from pipeline.measures import compute_summary_measures
from pipeline.store import get_connection


def test_pipeline_runtime_and_acceptance_metrics() -> None:
    """
    With seed 42:
    - Pipeline completes in under 60 seconds
    - Every injected hard-break type has recall >= 0.90 (R01 to R05, R11)
    - Queue precision at score >= 20 is >= 0.70 overall
    - Zero routine-only payments appear in the queue
    """
    t0 = time.time()
    summary = run_pipeline(seed=42)
    elapsed = time.time() - t0

    # 1. Pipeline runtime under 60 seconds
    assert elapsed < 60.0, f"Pipeline took {elapsed:.2f} s (expected < 60 s)"

    # 2. Measures and quality evaluation
    measures = compute_summary_measures()
    quality = measures.get("M8_quality", {})
    assert quality, "Detection quality measures M8 could not be computed!"

    # Overall precision >= 0.70
    precision = quality.get("overall_precision", 0.0)
    assert precision >= 0.70, f"Overall precision {precision:.4f} is below 0.70 threshold!"

    # Hard-break recall >= 0.90 for R01 to R05, R11
    # Types: DUPLICATE_CAPTURE, OVER_REFUND, REFUND_NO_CAPTURE, STATUS_MISMATCH, SETTLED_AMOUNT_MISMATCH, STUCK_AUTH
    hard_break_types = [
        "DUPLICATE_CAPTURE",
        "OVER_REFUND",
        "REFUND_NO_CAPTURE",
        "STATUS_MISMATCH",
        "SETTLED_AMOUNT_MISMATCH",
        "STUCK_AUTH",
    ]
    per_type = quality.get("per_type_recall", {})
    for hb in hard_break_types:
        rec = per_type.get(hb, {}).get("recall", 0.0)
        assert rec >= 0.90, f"Hard-break {hb} recall {rec:.4f} is below 0.90 threshold!"

    # 3. Zero routine-only payments appear in the queue
    conn = get_connection()
    routine_in_queue = conn.execute("""
    SELECT COUNT(*) AS c
    FROM review_queue q
    JOIN ledger l USING(payment_id)
    WHERE l.is_retry_success = 1
      AND l.capture_count = 1
      AND l.status_mismatch = 0
      AND l.settled_mismatch = 0
      AND l.over_refund_minor = 0
      AND l.refund_without_capture_minor = 0
      AND q.payment_id NOT IN (SELECT payment_id FROM findings);
    """).fetchone()["c"]
    conn.close()
    assert routine_in_queue == 0, f"Found {routine_in_queue} routine-only payments in review queue!"
