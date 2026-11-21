"""
Unit tests for payment lifecycle reconciliation engine.

Reads: Crafted event, refund, and status fixtures.
Returns: Pytest assertions covering Section 13.2 reconcile requirements.
"""

import pandas as pd
import pytest
from pipeline.reconcile import reconcile_ledger


def test_auth_capture_gives_settled() -> None:
    """AUTH + CAPTURE with no refund must reconcile to expected state SETTLED."""
    events = pd.DataFrame([
        {
            "event_id": "E1", "payment_id": "P1", "event_type": "AUTH", "attempt_no": 1,
            "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1",
            "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
        {
            "event_id": "E2", "payment_id": "P1", "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1",
            "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        }
    ])
    status = pd.DataFrame([
        {"payment_id": "P1", "reported_status": "SETTLED", "status_ts": "2026-09-01 10:05:00", "settled_minor": 100000}
    ])
    refunds = pd.DataFrame()

    res = reconcile_ledger(events, refunds, status)
    assert len(res) == 1
    row = res.iloc[0]
    assert row["expected_state"] == "SETTLED"
    assert row["captured_minor"] == 100000
    assert row["refunded_minor"] == 0
    assert row["net_minor"] == 100000
    assert row["status_mismatch"] == 0
    assert row["settled_mismatch"] == 0


def test_partial_and_full_refunds() -> None:
    """Partial refund -> PARTIALLY_REFUNDED; refund equal to capture -> REFUNDED."""
    # P_PART: Captured 100000, refunded 40000
    events_part = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_PART", "event_type": "AUTH", "attempt_no": 1, "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E2", "payment_id": "P_PART", "event_type": "CAPTURE", "attempt_no": 1, "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    refunds_part = pd.DataFrame([
        {"refund_id": "R1", "payment_id": "P_PART", "refund_ts": "2026-09-02 10:00:00", "refund_amount_minor": 40000, "reason_code": "CUSTOMER_REQUEST", "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"}
    ])
    status_part = pd.DataFrame([
        {"payment_id": "P_PART", "reported_status": "PARTIALLY_REFUNDED", "status_ts": "2026-09-02 12:00:00", "settled_minor": 100000}
    ])
    res_part = reconcile_ledger(events_part, refunds_part, status_part)
    row_part = res_part.iloc[0]
    assert row_part["expected_state"] == "PARTIALLY_REFUNDED"
    assert row_part["net_minor"] == 60000
    assert row_part["status_mismatch"] == 0

    # P_FULL: Captured 100000, refunded 100000
    events_full = pd.DataFrame([
        {"event_id": "E3", "payment_id": "P_FULL", "event_type": "AUTH", "attempt_no": 1, "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K2", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E4", "payment_id": "P_FULL", "event_type": "CAPTURE", "attempt_no": 1, "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K2", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    refunds_full = pd.DataFrame([
        {"refund_id": "R2", "payment_id": "P_FULL", "refund_ts": "2026-09-02 10:00:00", "refund_amount_minor": 100000, "reason_code": "DEFECTIVE", "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"}
    ])
    status_full = pd.DataFrame([
        {"payment_id": "P_FULL", "reported_status": "REFUNDED", "status_ts": "2026-09-02 12:00:00", "settled_minor": 100000}
    ])
    res_full = reconcile_ledger(events_full, refunds_full, status_full)
    row_full = res_full.iloc[0]
    assert row_full["expected_state"] == "REFUNDED"
    assert row_full["net_minor"] == 0


def test_over_refund_calculation() -> None:
    """Refund exceeding capture gives OVER_REFUNDED and correct over_refund_minor."""
    events = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_OVER", "event_type": "AUTH", "attempt_no": 1, "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E2", "payment_id": "P_OVER", "event_type": "CAPTURE", "attempt_no": 1, "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    refunds = pd.DataFrame([
        {"refund_id": "R1", "payment_id": "P_OVER", "refund_ts": "2026-09-02 10:00:00", "refund_amount_minor": 150000, "reason_code": "CUSTOMER_REQUEST", "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"}
    ])
    status = pd.DataFrame([
        {"payment_id": "P_OVER", "reported_status": "REFUNDED", "status_ts": "2026-09-02 12:00:00", "settled_minor": 100000}
    ])
    res = reconcile_ledger(events, refunds, status)
    row = res.iloc[0]
    assert row["expected_state"] == "OVER_REFUNDED"
    assert row["over_refund_minor"] == 50000
    assert row["net_minor"] == -50000


def test_pending_failed_refunds_do_not_reduce_net() -> None:
    """Refunds in PENDING or FAILED status must not reduce net_minor."""
    events = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_PEND", "event_type": "AUTH", "attempt_no": 1, "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E2", "payment_id": "P_PEND", "event_type": "CAPTURE", "attempt_no": 1, "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    refunds = pd.DataFrame([
        {"refund_id": "R1", "payment_id": "P_PEND", "refund_ts": "2026-09-02 10:00:00", "refund_amount_minor": 30000, "reason_code": "CUSTOMER_REQUEST", "refund_status": "PENDING", "initiated_by": "CUSTOMER"},
        {"refund_id": "R2", "payment_id": "P_PEND", "refund_ts": "2026-09-02 11:00:00", "refund_amount_minor": 20000, "reason_code": "DEFECTIVE", "refund_status": "FAILED", "initiated_by": "CUSTOMER"},
    ])
    status = pd.DataFrame([
        {"payment_id": "P_PEND", "reported_status": "SETTLED", "status_ts": "2026-09-02 12:00:00", "settled_minor": 100000}
    ])
    res = reconcile_ledger(events, refunds, status)
    row = res.iloc[0]
    assert row["refunded_minor"] == 0
    assert row["pending_refund_minor"] == 30000
    assert row["net_minor"] == 100000


def test_retry_success_and_duplicate_capture() -> None:
    """FAIL then AUTH+CAPTURE gives is_retry_success=1; two captures gives capture_count=2."""
    # Retry success
    events_retry = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_RET", "event_type": "FAIL", "attempt_no": 1, "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E2", "payment_id": "P_RET", "event_type": "AUTH", "attempt_no": 2, "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K2", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E3", "payment_id": "P_RET", "event_type": "CAPTURE", "attempt_no": 2, "event_ts": "2026-09-01 10:02:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 100000, "idempotency_key": "K2", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    res_ret = reconcile_ledger(events_retry, pd.DataFrame(), pd.DataFrame([{"payment_id": "P_RET", "reported_status": "SETTLED", "status_ts": "2026-09-01 10:05:00", "settled_minor": 100000}]))
    assert res_ret.iloc[0]["is_retry_success"] == 1
    assert res_ret.iloc[0]["capture_count"] == 1

    # Two captures
    events_dup = pd.DataFrame([
        {"event_id": "E4", "payment_id": "P_DUP", "event_type": "AUTH", "attempt_no": 1, "event_ts": "2026-09-01 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 50000, "idempotency_key": "K3", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E5", "payment_id": "P_DUP", "event_type": "CAPTURE", "attempt_no": 1, "event_ts": "2026-09-01 10:01:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 50000, "idempotency_key": "K3", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
        {"event_id": "E6", "payment_id": "P_DUP", "event_type": "CAPTURE", "attempt_no": 1, "event_ts": "2026-09-01 10:03:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 50000, "idempotency_key": "K4", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    res_dup = reconcile_ledger(events_dup, pd.DataFrame(), pd.DataFrame([{"payment_id": "P_DUP", "reported_status": "SETTLED", "status_ts": "2026-09-01 10:05:00", "settled_minor": 50000}]))
    row_dup = res_dup.iloc[0]
    assert row_dup["capture_count"] == 2
    assert row_dup["captured_minor"] == 50000
    assert row_dup["extra_capture_minor"] == 50000


def test_stuck_auth() -> None:
    """AUTH older than 3 days from DATA_END without capture/void/fail gives STUCK_AUTH."""
    events = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_STUCK", "event_type": "AUTH", "attempt_no": 1, "event_ts": "2026-10-15 10:00:00", "customer_id": "C1", "merchant_id": "M1", "amount_minor": 75000, "idempotency_key": "K1", "device_id": "D1", "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"},
    ])
    res = reconcile_ledger(events, pd.DataFrame(), pd.DataFrame([{"payment_id": "P_STUCK", "reported_status": "PENDING", "status_ts": "2026-10-15 10:05:00", "settled_minor": 0}]))
    assert res.iloc[0]["expected_state"] == "STUCK_AUTH"
