"""
Unit tests for SQLite storage layer, parameterised queries, and decision history.

Reads: In-memory or temporary test SQLite databases.
Returns: Pytest assertions covering Section 13.2 store requirements.
"""

from pathlib import Path
import tempfile
import pandas as pd
import pytest
import config

from pipeline.store import (
    init_db,
    save_decision,
    get_case,
    get_queue,
    load_pipeline_data,
)


@pytest.fixture
def temp_db_path() -> Path:
    """Create a temporary database path for isolated unit tests."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        yield Path(tmp_dir) / "test_payments.db"


def test_decision_history_append_only_and_latest_wins(temp_db_path: Path) -> None:
    """Decisions must append rows to review_decisions and latest decision must prevail."""
    init_db(temp_db_path)

    # Initially unreviewed
    case_empty = get_case("PAY_001", db_path=temp_db_path)
    assert len(case_empty["decisions"]) == 0

    # Review 1: NEEDS_MORE_INFO
    save_decision("PAY_001", "NEEDS_MORE_INFO", "investigator_1", "Initial triage note", db_path=temp_db_path)
    case_1 = get_case("PAY_001", db_path=temp_db_path)
    assert len(case_1["decisions"]) == 1
    assert case_1["decisions"].iloc[0]["decision"] == "NEEDS_MORE_INFO"

    # Review 2: CONFIRMED_ISSUE
    save_decision("PAY_001", "CONFIRMED_ISSUE", "investigator_2", "Evidence confirmed", db_path=temp_db_path)
    case_2 = get_case("PAY_001", db_path=temp_db_path)
    # History contains both entries
    assert len(case_2["decisions"]) == 2
    # Latest decision wins (most recent is index 0 in get_case)
    assert case_2["decisions"].iloc[0]["decision"] == "CONFIRMED_ISSUE"
    assert case_2["decisions"].iloc[1]["decision"] == "NEEDS_MORE_INFO"


def test_parameterised_queries_safe_against_sql_injection(temp_db_path: Path) -> None:
    """Queries must use parameterised inputs and not be vulnerable to SQL injection."""
    init_db(temp_db_path)
    # Search with SQL injection attempt string
    malicious_id = "PAY_001' OR '1'='1"
    # Should execute safely with 0 results, not crash or return all rows
    case = get_case(malicious_id, db_path=temp_db_path)
    assert case["ledger"] is None
    assert len(case["events"]) == 0


def test_get_queue_limit() -> None:
    """Verify get_queue correctly respects limit parameter."""
    if not config.DB_PATH.exists():
        pytest.skip("DB not populated.")
    q_top5 = get_queue(min_score=1, limit=5)
    assert len(q_top5) <= 5
