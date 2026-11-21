"""
Unit tests for scoring, severity banding, non-overlapping exposure, and priority ranking.

Reads: Hand-crafted findings and ledger DataFrames.
Returns: Pytest assertions covering Section 13.2 score requirements.
"""

import pandas as pd
import pytest
from pipeline.score import compute_scores, get_severity_band


def test_severity_band_edges() -> None:
    """Verify exact severity band boundary conditions (19/20/39/40/69/70)."""
    assert get_severity_band(0) == "ROUTINE"
    assert get_severity_band(1) == "LOW"
    assert get_severity_band(19) == "LOW"
    assert get_severity_band(20) == "MEDIUM"
    assert get_severity_band(39) == "MEDIUM"
    assert get_severity_band(40) == "HIGH"
    assert get_severity_band(69) == "HIGH"
    assert get_severity_band(70) == "CRITICAL"
    assert get_severity_band(100) == "CRITICAL"


def test_score_cap_at_100() -> None:
    """Scores summing above 100 must be capped at 100."""
    findings = pd.DataFrame([
        {"payment_id": "P_HIGH", "rule_id": "R01", "rule_name": "DUPLICATE_CAPTURE", "points": 40, "exposure_minor": 100000},
        {"payment_id": "P_HIGH", "rule_id": "R02", "rule_name": "OVER_REFUND", "points": 45, "exposure_minor": 80000},
        {"payment_id": "P_HIGH", "rule_id": "R06", "rule_name": "POSSIBLE_DOUBLE_CHARGE", "points": 30, "exposure_minor": 100000},
    ])
    # 40 + 45 + 30 = 115 -> must be capped at 100
    ledger = pd.DataFrame([
        {
            "payment_id": "P_HIGH", "customer_id": "C1", "merchant_id": "M1", "device_id": "D1",
            "captured_minor": 100000, "refunded_minor": 80000, "net_minor": 20000,
            "expected_state": "PARTIALLY_REFUNDED", "reported_status": "PARTIALLY_REFUNDED"
        }
    ])
    res = compute_scores(findings, ledger)
    assert len(res) == 1
    row = res.iloc[0]
    assert row["risk_score"] == 100
    assert row["severity"] == "CRITICAL"


def test_exposure_uses_max_not_sum() -> None:
    """Exposure calculation must take MAX(exposure_minor) across fired rules per payment, never summing."""
    findings = pd.DataFrame([
        {"payment_id": "P_EXP", "rule_id": "R01", "rule_name": "DUPLICATE_CAPTURE", "points": 40, "exposure_minor": 125000},
        {"payment_id": "P_EXP", "rule_id": "R04", "rule_name": "STATUS_MISMATCH", "points": 25, "exposure_minor": 80000},
    ])
    # Max exposure is 125000 (not 125000 + 80000 = 205000)
    ledger = pd.DataFrame([
        {
            "payment_id": "P_EXP", "customer_id": "C1", "merchant_id": "M1", "device_id": "D1",
            "captured_minor": 125000, "refunded_minor": 0, "net_minor": 125000,
            "expected_state": "SETTLED", "reported_status": "FAILED"
        }
    ])
    res = compute_scores(findings, ledger)
    assert len(res) == 1
    assert res.iloc[0]["exposure_minor"] == 125000


def test_routine_items_score_zero() -> None:
    """Payments without findings must not appear in review queue and have 0 points."""
    findings = pd.DataFrame(columns=["payment_id", "rule_id", "rule_name", "points", "exposure_minor"])
    ledger = pd.DataFrame([
        {
            "payment_id": "P_ROUTINE", "customer_id": "C1", "merchant_id": "M1", "device_id": "D1",
            "captured_minor": 50000, "refunded_minor": 0, "net_minor": 50000,
            "expected_state": "SETTLED", "reported_status": "SETTLED"
        }
    ])
    res = compute_scores(findings, ledger)
    assert len(res) == 0
