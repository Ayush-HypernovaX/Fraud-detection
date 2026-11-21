"""
Unit tests for data cleaning, standardisation, parsing, and deduplication rules.

Reads: Hand-crafted test DataFrames.
Returns: Pytest assertions covering Section 13.2 clean requirements.
"""

import pandas as pd
import pytest
from pipeline.clean import (
    _clean_str_id,
    _parse_timestamp,
    _parse_amount_to_minor,
    clean_events,
)


def test_id_normalisation() -> None:
    """Whitespace and mixed casing in IDs must be stripped and uppercase."""
    assert _clean_str_id(" cust_0012 ") == "CUST_0012"
    assert _clean_str_id("Pay_000345") == "PAY_000345"
    assert _clean_str_id("   ") is None
    assert _clean_str_id(None) is None


def test_amount_parsing_to_minor() -> None:
    """Amounts with commas and currency signs must be converted to integer paise."""
    assert _parse_amount_to_minor("1,250.00") == 125000
    assert _parse_amount_to_minor("₹1,250.00") == 125000
    assert _parse_amount_to_minor("₹ 10.50") == 1050
    assert _parse_amount_to_minor("0.05") == 5
    assert _parse_amount_to_minor("0.00") == 0


def test_timestamp_parsing_explicit_formats() -> None:
    """Timestamps must parse with explicit formats (03/09/2026 14:22 -> 2026-09-03 14:22:00)."""
    # DD/MM/YYYY HH:MM -> 03 Sept 2026
    assert _parse_timestamp("03/09/2026 14:22") == "2026-09-03 14:22:00"
    # ISO with Z
    assert _parse_timestamp("2026-09-03T14:22:00Z") == "2026-09-03 14:22:00"
    # Standard YYYY-MM-DD HH:MM:SS
    assert _parse_timestamp("2026-09-03 14:22:00") == "2026-09-03 14:22:00"
    # Unparseable "N/A"
    assert _parse_timestamp("N/A") is None
    assert _parse_timestamp("") is None


def test_clean_events_rejections() -> None:
    """Zero/negative amounts, N/A timestamps, and non-INR currency must be rejected."""
    dq_log = []
    raw_df = pd.DataFrame([
        {
            "event_id": "EVT_1", "payment_id": "PAY_1", "event_type": "AUTH", "attempt_no": 1,
            "event_ts": "2026-09-01 10:00:00", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "-50.00", "currency": "INR", "idempotency_key": "ID_1", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
        {
            "event_id": "EVT_2", "payment_id": "PAY_2", "event_type": "AUTH", "attempt_no": 1,
            "event_ts": "N/A", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "100.00", "currency": "INR", "idempotency_key": "ID_2", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
        {
            "event_id": "EVT_3", "payment_id": "PAY_3", "event_type": "AUTH", "attempt_no": 1,
            "event_ts": "2026-09-01 10:00:00", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "100.00", "currency": "USD", "idempotency_key": "ID_3", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
    ])
    stg, dropped, l1, l2, rej = clean_events(raw_df, dq_log)
    assert len(stg) == 0
    assert rej == 3


def test_clean_events_deduplication_tiers() -> None:
    """
    Test deduplication tiers:
    - L1 exact duplicate dropped
    - L2 idempotent re-delivery dropped
    - L3 suspicious duplicate (2nd capture with different idempotency key) KEPT
    """
    dq_log = []
    raw_df = pd.DataFrame([
        # Canonical event
        {
            "event_id": "EVT_01", "payment_id": "PAY_01", "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": "2026-09-01 10:00:00", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "500.00", "currency": "INR", "idempotency_key": "IDEM_A", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
        # L1 exact duplicate (same event_id)
        {
            "event_id": "EVT_01", "payment_id": "PAY_01", "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": "2026-09-01 10:00:00", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "500.00", "currency": "INR", "idempotency_key": "IDEM_A", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
        # L2 idempotent redelivery (diff event_id, same idempotency_key, within 24h)
        {
            "event_id": "EVT_02", "payment_id": "PAY_01", "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": "2026-09-01 10:15:00", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "500.00", "currency": "INR", "idempotency_key": "IDEM_A", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
        # L3 suspicious duplicate: 2nd capture, different idempotency key! Must be KEPT!
        {
            "event_id": "EVT_03", "payment_id": "PAY_01", "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": "2026-09-01 10:20:00", "customer_id": "CUST_1", "merchant_id": "M_1",
            "amount": "500.00", "currency": "INR", "idempotency_key": "IDEM_B", "device_id": "D_1",
            "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        },
    ])
    stg, dropped, l1, l2, rej = clean_events(raw_df, dq_log)

    assert l1 == 1
    assert l2 == 1
    assert len(stg) == 2
    # The two kept events must be EVT_01 and EVT_03
    assert set(stg["event_id"].tolist()) == {"EVT_01", "EVT_03"}
    assert len(dropped) == 2
