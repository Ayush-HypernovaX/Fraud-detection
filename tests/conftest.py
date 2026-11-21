"""
Shared pytest fixtures and test database builders.

Reads: None.
Returns: Mock DataFrames, temp SQLite in-memory databases, and sample records.
"""

import pytest
import pandas as pd
import sqlite3
from typing import Generator


@pytest.fixture
def sample_events_df() -> pd.DataFrame:
    """Fixture providing a minimal cleaned events DataFrame."""
    return pd.DataFrame(
        [
            {
                "event_id": "EVT_001",
                "payment_id": "PAY_001",
                "event_type": "AUTH",
                "attempt_no": 1,
                "event_ts": "2026-09-10 10:00:00",
                "customer_id": "CUST_001",
                "merchant_id": "MERCH_001",
                "amount_minor": 100000,
                "idempotency_key": "IDEM_001",
                "device_id": "DEV_001",
                "payment_method": "CARD",
                "channel": "WEB",
                "source_system": "GATEWAY",
            },
            {
                "event_id": "EVT_002",
                "payment_id": "PAY_001",
                "event_type": "CAPTURE",
                "attempt_no": 1,
                "event_ts": "2026-09-10 10:02:00",
                "customer_id": "CUST_001",
                "merchant_id": "MERCH_001",
                "amount_minor": 100000,
                "idempotency_key": "IDEM_002",
                "device_id": "DEV_001",
                "payment_method": "CARD",
                "channel": "WEB",
                "source_system": "GATEWAY",
            },
        ]
    )
