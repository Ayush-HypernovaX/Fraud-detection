"""
Unit tests for anomaly detection rules R01-R13.

Reads: Crafted positive cases and near-miss test cases.
Returns: Pytest assertions verifying sensitivity and specificity of rules.
"""

import pandas as pd
import pytest
from pipeline.rules import evaluate_rules


def test_r06_double_charge_window_and_near_miss() -> None:
    """R06 fires for payments captured within 5 min, but NOT at 5:01 minutes."""
    # Positive case: 4.5 minutes apart
    ledger_pos = pd.DataFrame([
        {"payment_id": "P1", "customer_id": "C1", "merchant_id": "M1", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0, "device_id": "D1"},
        {"payment_id": "P2", "customer_id": "C1", "merchant_id": "M1", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:04:30", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0, "device_id": "D1"},
    ])
    f_pos = evaluate_rules(ledger_pos, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert "R06" in f_pos["rule_id"].values

    # Near-miss case: 5 minutes and 1 second apart (5.016 min)
    ledger_miss = pd.DataFrame([
        {"payment_id": "P3", "customer_id": "C2", "merchant_id": "M1", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0, "device_id": "D1"},
        {"payment_id": "P4", "customer_id": "C2", "merchant_id": "M1", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:05:01", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0, "device_id": "D1"},
    ])
    f_miss = evaluate_rules(ledger_miss, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert "R06" not in f_miss["rule_id"].values


def test_r07_retry_storm_and_near_miss() -> None:
    """R07 fires on 4 attempts in 10 min, but NOT on 3 attempts or 4 attempts in 11 minutes."""
    # Near-miss 1: 3 attempts in 5 minutes (attempt_count < 4)
    ledger_3att = pd.DataFrame([
        {"payment_id": "P_3ATT", "customer_id": "C1", "merchant_id": "M1", "captured_minor": 0, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 0, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 3, "expected_state": "FAILED", "refunded_minor": 0, "authorized_minor": 0, "extra_capture_minor": 0, "device_id": "D1"},
    ])
    f_3att = evaluate_rules(ledger_3att, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert "R07" not in f_3att["rule_id"].values

    # Near-miss 2: 4 attempts spanning 11 minutes
    ledger_4att = pd.DataFrame([
        {"payment_id": "P_11MIN", "customer_id": "C1", "merchant_id": "M1", "captured_minor": 0, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 0, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 4, "expected_state": "FAILED", "refunded_minor": 0, "authorized_minor": 0, "extra_capture_minor": 0, "device_id": "D1"},
    ])
    evs_11min = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:00:00"},
        {"event_id": "E2", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:03:00"},
        {"event_id": "E3", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:07:00"},
        {"event_id": "E4", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:11:00"},
    ])
    f_11min = evaluate_rules(ledger_4att, evs_11min, pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert "R07" not in f_11min["rule_id"].values

    # Positive case: 4 attempts spanning 6 minutes
    evs_6min = pd.DataFrame([
        {"event_id": "E1", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:00:00"},
        {"event_id": "E2", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:02:00"},
        {"event_id": "E3", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:04:00"},
        {"event_id": "E4", "payment_id": "P_11MIN", "event_ts": "2026-09-01 10:06:00"},
    ])
    f_pos = evaluate_rules(ledger_4att, evs_6min, pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert "R07" in f_pos["rule_id"].values


def test_r09_shared_device_and_near_miss() -> None:
    """R09 fires on device with 5 customers, but NOT on device with 4 customers."""
    devices = pd.DataFrame([
        {"device_id": "DEV_4", "distinct_customers_30d": 4},
        {"device_id": "DEV_5", "distinct_customers_30d": 5},
    ])
    ledger = pd.DataFrame([
        {"payment_id": "P_D4", "customer_id": "C1", "merchant_id": "M1", "device_id": "DEV_4", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0},
        {"payment_id": "P_D5", "customer_id": "C2", "merchant_id": "M1", "device_id": "DEV_5", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0},
    ])
    findings = evaluate_rules(ledger, pd.DataFrame(), pd.DataFrame(), devices, pd.DataFrame())
    r09_pids = findings[findings["rule_id"] == "R09"]["payment_id"].tolist()
    assert "P_D5" in r09_pids
    assert "P_D4" not in r09_pids


def test_r10_outlier_mad_zero_skips() -> None:
    """R10 skips if MAD == 0 or merchant has < 20 captures."""
    # 25 payments with identical captured amount 100000 -> MAD == 0
    ledger_rows = [
        {"payment_id": f"P_MAD_{i}", "customer_id": "C1", "merchant_id": "M_FLAT", "captured_minor": 100000, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 100000, "extra_capture_minor": 0, "device_id": "D1"}
        for i in range(25)
    ]
    # Add one high outlier:
    ledger_rows.append(
        {"payment_id": "P_OUT", "customer_id": "C1", "merchant_id": "M_FLAT", "captured_minor": 500000, "first_event_ts": "2026-09-01 10:00:00", "capture_count": 1, "over_refund_minor": 0, "refund_without_capture_minor": 0, "status_mismatch": 0, "settled_mismatch": 0, "attempt_count": 1, "expected_state": "SETTLED", "refunded_minor": 0, "authorized_minor": 500000, "extra_capture_minor": 0, "device_id": "D1"}
    )
    df = pd.DataFrame(ledger_rows)
    findings = evaluate_rules(df, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    # Since MAD of [100k ... 100k, 500k] is 0 (median is 100k, abs diffs are mostly 0), MAD == 0 should skip cleanly without error
    assert "R10" not in findings["rule_id"].values
