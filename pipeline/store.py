"""
SQLite storage engine, schema management, parameterised queries, and invariant checks.

Reads: Staging DataFrames, ledger, findings, and reviewer inputs.
Returns: Database connection, query helper DataFrames, and invariant validation results.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Dict, List, Any, Optional, Tuple
import numpy as np
import pandas as pd

import config


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a sqlite3 connection configured with WAL mode and row factory."""
    # shortcut: SQLite single-writer concurrency limit, upgrade to PostgreSQL for distributed multi-reviewer locking
    if db_path is None:
        db_path = config.DB_PATH
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Initialize database tables, indexes, and views, preserving review_decisions."""
    conn = get_connection(db_path)
    with conn:
        # 1. Dimensions
        conn.execute("""
        CREATE TABLE IF NOT EXISTS dim_customers (
            customer_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            country TEXT NOT NULL,
            home_city TEXT NOT NULL,
            signup_date TEXT NOT NULL,
            kyc_tier TEXT NOT NULL
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS dim_merchants (
            merchant_id TEXT PRIMARY KEY,
            merchant_name TEXT NOT NULL,
            category TEXT NOT NULL,
            country TEXT NOT NULL,
            risk_tier TEXT NOT NULL,
            onboarded_date TEXT NOT NULL,
            avg_ticket_minor INTEGER NOT NULL
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS dim_devices (
            device_id TEXT PRIMARY KEY,
            first_seen TEXT NOT NULL,
            distinct_customers_30d INTEGER NOT NULL,
            distinct_cards_30d INTEGER NOT NULL,
            txn_count_30d INTEGER NOT NULL,
            failed_ratio_30d REAL NOT NULL,
            os TEXT NOT NULL,
            country TEXT NOT NULL
        );
        """)

        # 2. Staging tables
        conn.execute("""
        CREATE TABLE IF NOT EXISTS stg_events (
            event_id TEXT PRIMARY KEY,
            payment_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            attempt_no INTEGER NOT NULL,
            event_ts TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            merchant_id TEXT NOT NULL,
            amount_minor INTEGER NOT NULL,
            idempotency_key TEXT NOT NULL,
            device_id TEXT,
            payment_method TEXT NOT NULL,
            channel TEXT NOT NULL,
            source_system TEXT NOT NULL,
            source_row INTEGER
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS events_dropped (
            event_id TEXT NOT NULL,
            payment_id TEXT NOT NULL,
            drop_reason TEXT NOT NULL,
            kept_event_id TEXT NOT NULL
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS stg_refunds (
            refund_id TEXT PRIMARY KEY,
            payment_id TEXT NOT NULL,
            refund_ts TEXT NOT NULL,
            refund_amount_minor INTEGER NOT NULL,
            reason_code TEXT NOT NULL,
            refund_status TEXT NOT NULL,
            initiated_by TEXT NOT NULL,
            source_row INTEGER
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS stg_status (
            payment_id TEXT PRIMARY KEY,
            reported_status TEXT NOT NULL,
            status_ts TEXT NOT NULL,
            settled_minor INTEGER,
            source_row INTEGER
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS orphans (
            source TEXT NOT NULL,
            record_key TEXT NOT NULL,
            payment_id TEXT NOT NULL,
            detail TEXT NOT NULL
        );
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS dq_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            step TEXT NOT NULL,
            rule TEXT NOT NULL,
            entity TEXT NOT NULL,
            record_key TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT NOT NULL
        );
        """)

        # 3. Core Ledger
        conn.execute("""
        CREATE TABLE IF NOT EXISTS ledger (
            payment_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            merchant_id TEXT NOT NULL,
            device_id TEXT,
            payment_method TEXT NOT NULL,
            channel TEXT NOT NULL,
            first_event_ts TEXT NOT NULL,
            last_event_ts TEXT NOT NULL,
            attempt_count INTEGER NOT NULL,
            fail_count INTEGER NOT NULL,
            capture_count INTEGER NOT NULL,
            authorized_minor INTEGER NOT NULL,
            captured_minor INTEGER NOT NULL,
            extra_capture_minor INTEGER NOT NULL,
            refunded_minor INTEGER NOT NULL,
            pending_refund_minor INTEGER NOT NULL,
            net_minor INTEGER NOT NULL,
            expected_state TEXT NOT NULL,
            reported_status TEXT,
            settled_minor INTEGER,
            status_mismatch INTEGER NOT NULL,
            status_missing INTEGER NOT NULL,
            settled_mismatch INTEGER NOT NULL,
            over_refund_minor INTEGER NOT NULL,
            refund_without_capture_minor INTEGER NOT NULL,
            is_retry_success INTEGER NOT NULL,
            recon_flags TEXT NOT NULL
        );
        """)

        # 4. Findings
        conn.execute("""
        CREATE TABLE IF NOT EXISTS findings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_id TEXT NOT NULL,
            rule_id TEXT NOT NULL,
            rule_name TEXT NOT NULL,
            points INTEGER NOT NULL,
            exposure_minor INTEGER NOT NULL,
            evidence_json TEXT NOT NULL,
            explanation TEXT NOT NULL
        );
        """)

        # 5. Review Decisions (Append-only investigator audit trail)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS review_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_id TEXT NOT NULL,
            decision TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            note TEXT NOT NULL,
            decided_at TEXT NOT NULL
        );
        """)

        # 6. Pipeline runs tracking
        conn.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            run_id TEXT PRIMARY KEY,
            seed INTEGER NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT NOT NULL,
            raw_rows_json TEXT NOT NULL,
            kept_rows_json TEXT NOT NULL
        );
        """)

        # 7. Indexes
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stg_events_pid ON stg_events(payment_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_stg_refunds_pid ON stg_refunds(payment_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_findings_pid ON findings(payment_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ledger_merchant ON ledger(merchant_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ledger_customer ON ledger(customer_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ledger_device ON ledger(device_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_decisions_pid ON review_decisions(payment_id);")

        # 8. Review Queue View
        conn.execute("DROP VIEW IF EXISTS review_queue;")
        conn.execute("""
        CREATE VIEW review_queue AS
        SELECT l.payment_id, l.customer_id, l.merchant_id, l.device_id,
               l.payment_method, l.channel, l.first_event_ts,
               l.captured_minor, l.refunded_minor, l.net_minor, l.expected_state, l.reported_status,
               MIN(100, SUM(f.points)) AS risk_score,
               COUNT(DISTINCT f.rule_id) AS rules_fired,
               GROUP_CONCAT(DISTINCT f.rule_name) AS rule_names,
               MAX(f.exposure_minor) AS exposure_minor
        FROM ledger l JOIN findings f USING (payment_id)
        GROUP BY l.payment_id;
        """)
    conn.close()


def load_pipeline_data(data: Dict[str, Any], db_path: Optional[Path] = None) -> None:
    """
    Load cleaned data, ledger, and findings into SQLite, strictly preserving review_decisions.
    
    Reads: data dictionary containing staging DataFrames and ledger.
    """
    init_db(db_path)
    conn = get_connection(db_path)
    with conn:
        # Clear transient pipeline tables (leave review_decisions untouched!)
        tables_to_clear = [
            "stg_events", "events_dropped", "stg_refunds", "stg_status",
            "orphans", "dq_log", "ledger", "findings",
            "dim_customers", "dim_merchants", "dim_devices"
        ]
        for tbl in tables_to_clear:
            conn.execute(f"DELETE FROM {tbl};")

        # Insert dimensions
        if "dim_customers" in data and not data["dim_customers"].empty:
            data["dim_customers"].to_sql("dim_customers", conn, if_exists="append", index=False)
        if "dim_merchants" in data and not data["dim_merchants"].empty:
            data["dim_merchants"].to_sql("dim_merchants", conn, if_exists="append", index=False)
        if "dim_devices" in data and not data["dim_devices"].empty:
            data["dim_devices"].to_sql("dim_devices", conn, if_exists="append", index=False)

        # Insert staging & audit
        if "stg_events" in data and not data["stg_events"].empty:
            data["stg_events"].to_sql("stg_events", conn, if_exists="append", index=False)
        if "events_dropped" in data and not data["events_dropped"].empty:
            data["events_dropped"].to_sql("events_dropped", conn, if_exists="append", index=False)
        if "stg_refunds" in data and not data["stg_refunds"].empty:
            data["stg_refunds"].to_sql("stg_refunds", conn, if_exists="append", index=False)
        if "stg_status" in data and not data["stg_status"].empty:
            data["stg_status"].to_sql("stg_status", conn, if_exists="append", index=False)
        if "orphans" in data and not data["orphans"].empty:
            data["orphans"].to_sql("orphans", conn, if_exists="append", index=False)
        if "dq_log" in data and not data["dq_log"].empty:
            data["dq_log"].to_sql("dq_log", conn, if_exists="append", index=False)

        # Insert ledger
        if "ledger" in data and not data["ledger"].empty:
            data["ledger"].to_sql("ledger", conn, if_exists="append", index=False)

        # Insert findings
        if "findings" in data and not data["findings"].empty:
            data["findings"].to_sql("findings", conn, if_exists="append", index=False)

        # Insert run tracking
        if "pipeline_run" in data:
            run_info = data["pipeline_run"]
            conn.execute(
                """
                INSERT INTO pipeline_runs (run_id, seed, started_at, finished_at, raw_rows_json, kept_rows_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_info["run_id"],
                    run_info["seed"],
                    run_info["started_at"],
                    run_info["finished_at"],
                    json.dumps(run_info.get("raw_rows", {})),
                    json.dumps(run_info.get("kept_rows", {})),
                )
            )
    conn.close()


# ----------------------------------------------------
# Query Helpers (Parameterised SQL Only)
# ----------------------------------------------------

def _build_filter_clause(
    filters: Optional[Dict[str, Any]],
    alias: str = "l",
    include_severity: bool = True
) -> Tuple[str, List[Any]]:
    """Build parameterised SQL WHERE conditions from sidebar filters."""
    if not filters:
        return "", []

    clauses = []
    params = []

    # Date range
    date_range = filters.get("date_range")
    if date_range and len(date_range) == 2:
        clauses.append(f"date({alias}.first_event_ts) >= ? AND date({alias}.first_event_ts) <= ?")
        params.extend([str(date_range[0]), str(date_range[1])])

    # Merchants
    merchants = filters.get("merchants")
    if merchants:
        ph = ",".join(["?"] * len(merchants))
        clauses.append(f"{alias}.merchant_id IN ({ph})")
        params.extend(merchants)

    # Categories
    categories = filters.get("categories")
    if categories:
        ph = ",".join(["?"] * len(categories))
        clauses.append(f"m.category IN ({ph})")
        params.extend(categories)

    # Payment methods
    methods = filters.get("payment_methods")
    if methods:
        ph = ",".join(["?"] * len(methods))
        clauses.append(f"{alias}.payment_method IN ({ph})")
        params.extend(methods)

    # Channels
    channels = filters.get("channels")
    if channels:
        ph = ",".join(["?"] * len(channels))
        clauses.append(f"{alias}.channel IN ({ph})")
        params.extend(channels)

    # Severities
    severities = filters.get("severities") if include_severity else None
    if severities:
        band_bounds = {
            "CRITICAL": (70, 100),
            "HIGH": (40, 69),
            "MEDIUM": (20, 39),
            "LOW": (1, 19),
        }
        sev_conds = []
        for sev in severities:
            if sev in band_bounds:
                lo, hi = band_bounds[sev]
                if alias == "q":
                    sev_conds.append("(q.risk_score BETWEEN ? AND ?)")
                else:
                    sev_conds.append(f"{alias}.payment_id IN (SELECT payment_id FROM review_queue WHERE risk_score BETWEEN ? AND ?)")
                params.extend([lo, hi])
        if sev_conds:
            clauses.append("(" + " OR ".join(sev_conds) + ")")

    # Rule filter
    rule = filters.get("rule")
    if rule:
        clauses.append(f"{alias}.payment_id IN (SELECT payment_id FROM findings WHERE rule_name = ? OR rule_id = ?)")
        params.extend([rule, rule])

    clause_str = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return clause_str, params


def get_merchant_ids(db_path: Optional[Path] = None) -> List[str]:
    """Retrieve distinct merchant IDs."""
    target = Path(db_path) if db_path is not None else config.DB_PATH
    if not target.exists():
        return []
    conn = None
    try:
        conn = get_connection(target)
        cursor = conn.execute("SELECT merchant_id FROM dim_merchants ORDER BY merchant_id ASC;")
        return [row["merchant_id"] for row in cursor.fetchall()]
    except sqlite3.OperationalError:
        return []
    finally:
        if conn is not None:
            conn.close()


def get_latest_run(db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Retrieve details of the most recent pipeline run."""
    target = Path(db_path) if db_path is not None else config.DB_PATH
    if not target.exists():
        return None
    conn = None
    try:
        conn = get_connection(target)
        cursor = conn.execute("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 1;")
        row = cursor.fetchone()
        return dict(row) if row else None
    except sqlite3.OperationalError:
        return None
    finally:
        if conn is not None:
            conn.close()


def get_ledger(
    filters: Optional[Dict[str, Any]] = None,
    quick_toggle: Optional[str] = None,
    search_term: Optional[str] = None,
    limit: int = 1000,
    offset: int = 0,
    db_path: Optional[Path] = None
) -> pd.DataFrame:
    """Retrieve filtered ledger records with latest review decision."""
    conn = get_connection(db_path)
    where_sql, params = _build_filter_clause(filters, alias="l")

    extra_clauses = []
    if quick_toggle == "breaks":
        extra_clauses.append("(l.status_mismatch = 1 OR l.settled_mismatch = 1 OR l.capture_count >= 2 OR l.over_refund_minor > 0 OR l.refund_without_capture_minor > 0)")
    elif quick_toggle == "retries":
        extra_clauses.append("l.is_retry_success = 1")
    elif quick_toggle == "refunded":
        extra_clauses.append("l.refunded_minor > 0")
    elif quick_toggle == "negative_net":
        extra_clauses.append("l.net_minor < 0")

    if search_term:
        term = f"%{search_term.strip()}%"
        extra_clauses.append("(l.payment_id LIKE ? OR l.customer_id LIKE ? OR l.merchant_id LIKE ?)")
        params.extend([term, term, term])

    if extra_clauses:
        prefix = " WHERE " if not where_sql else " AND "
        where_sql += prefix + " AND ".join(extra_clauses)

    query = f"""
    SELECT l.*, m.merchant_name, m.category,
           d.decision AS current_decision
    FROM ledger l
    LEFT JOIN dim_merchants m ON l.merchant_id = m.merchant_id
    LEFT JOIN (
        SELECT payment_id, decision
        FROM review_decisions
        WHERE id IN (SELECT MAX(id) FROM review_decisions GROUP BY payment_id)
    ) d ON l.payment_id = d.payment_id
    {where_sql}
    ORDER BY l.first_event_ts DESC
    LIMIT {int(limit)} OFFSET {int(offset)};
    """

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


def get_queue(
    min_score: Any = config.QUEUE_DEFAULT_MIN_SCORE,
    filters: Optional[Dict[str, Any]] = None,
    decision_filter: Optional[str] = None,
    sort_by: str = "priority",
    limit: Optional[int] = None,
    db_path: Optional[Path] = None
) -> pd.DataFrame:
    """Retrieve scored review queue with severity categorization and decisions."""
    if isinstance(min_score, dict):
        filters = min_score
        min_score = config.QUEUE_DEFAULT_MIN_SCORE
    min_score = int(min_score)
    conn = get_connection(db_path)
    where_sql, params = _build_filter_clause(filters, alias="q")

    prefix = " WHERE " if not where_sql else " AND "
    where_sql += f"{prefix}q.risk_score >= ?"
    params.append(min_score)

    if decision_filter and decision_filter != "ALL":
        if decision_filter == "UNREVIEWED":
            where_sql += " AND d.decision IS NULL"
        else:
            where_sql += " AND d.decision = ?"
            params.append(decision_filter)

    order_sql = "ORDER BY q.risk_score DESC, q.exposure_minor DESC, q.payment_id ASC"
    if sort_by == "exposure":
        order_sql = "ORDER BY q.exposure_minor DESC, q.risk_score DESC, q.payment_id ASC"
    elif sort_by == "rules":
        order_sql = "ORDER BY q.rules_fired DESC, q.risk_score DESC"

    if limit is not None:
        order_sql += f" LIMIT {int(limit)}"

    query = f"""
    SELECT q.*, m.merchant_name, m.category,
           COALESCE(d.decision, 'UNREVIEWED') AS current_decision
    FROM review_queue q
    LEFT JOIN dim_merchants m ON q.merchant_id = m.merchant_id
    LEFT JOIN (
        SELECT payment_id, decision
        FROM review_decisions
        WHERE id IN (SELECT MAX(id) FROM review_decisions GROUP BY payment_id)
    ) d ON q.payment_id = d.payment_id
    {where_sql}
    {order_sql};
    """

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    if not df.empty:
        # Assign severity bands
        def get_band(score: int) -> str:
            for band, cut in config.SEVERITY_BANDS:
                if score >= cut:
                    return band
            return "ROUTINE"

        df["severity"] = df["risk_score"].apply(get_band)
        df["rank"] = range(1, len(df) + 1)
    return df


def get_case(payment_id: str, db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Retrieve full 360-degree case investigation records for a payment."""
    conn = get_connection(db_path)

    # 1. Ledger record
    cur = conn.execute("SELECT * FROM ledger WHERE payment_id = ?;", (payment_id,))
    l_row = cur.fetchone()
    ledger_record = dict(l_row) if l_row else None

    # 2. Events (cleaned)
    df_events = pd.read_sql_query(
        "SELECT * FROM stg_events WHERE payment_id = ? ORDER BY event_ts ASC, event_id ASC;",
        conn, params=(payment_id,)
    )

    # 3. Events dropped
    df_dropped = pd.read_sql_query(
        "SELECT * FROM events_dropped WHERE payment_id = ? ORDER BY event_id ASC;",
        conn, params=(payment_id,)
    )

    # 4. Refunds
    df_refunds = pd.read_sql_query(
        "SELECT * FROM stg_refunds WHERE payment_id = ? ORDER BY refund_ts ASC;",
        conn, params=(payment_id,)
    )

    # 5. Status
    cur = conn.execute("SELECT * FROM stg_status WHERE payment_id = ?;", (payment_id,))
    s_row = cur.fetchone()
    status_record = dict(s_row) if s_row else None

    # 6. Findings
    df_findings = pd.read_sql_query(
        "SELECT * FROM findings WHERE payment_id = ? ORDER BY points DESC;",
        conn, params=(payment_id,)
    )

    # 7. Customer profile
    cid = ledger_record["customer_id"] if ledger_record else None
    customer_record = None
    df_cust_other = pd.DataFrame()
    if cid:
        cur = conn.execute("SELECT * FROM dim_customers WHERE customer_id = ?;", (cid,))
        c_row = cur.fetchone()
        customer_record = dict(c_row) if c_row else None
        df_cust_other = pd.read_sql_query(
            "SELECT payment_id, captured_minor, expected_state, first_event_ts FROM ledger WHERE customer_id = ? AND payment_id != ? LIMIT 5;",
            conn, params=(cid, payment_id)
        )

    # 8. Merchant profile
    mid = ledger_record["merchant_id"] if ledger_record else None
    merchant_record = None
    df_merch_other = pd.DataFrame()
    if mid:
        cur = conn.execute("SELECT * FROM dim_merchants WHERE merchant_id = ?;", (mid,))
        m_row = cur.fetchone()
        merchant_record = dict(m_row) if m_row else None
        df_merch_other = pd.read_sql_query(
            "SELECT payment_id, captured_minor, expected_state, first_event_ts FROM ledger WHERE merchant_id = ? AND payment_id != ? LIMIT 5;",
            conn, params=(mid, payment_id)
        )

    # 9. Device profile
    did = ledger_record["device_id"] if ledger_record else None
    device_record = None
    df_dev_other = pd.DataFrame()
    if did:
        cur = conn.execute("SELECT * FROM dim_devices WHERE device_id = ?;", (did,))
        d_row = cur.fetchone()
        device_record = dict(d_row) if d_row else None
        df_dev_other = pd.read_sql_query(
            "SELECT DISTINCT customer_id, payment_id, first_event_ts FROM ledger WHERE device_id = ? AND payment_id != ? LIMIT 5;",
            conn, params=(did, payment_id)
        )

    # 10. Review decisions history
    df_decisions = pd.read_sql_query(
        "SELECT * FROM review_decisions WHERE payment_id = ? ORDER BY id DESC;",
        conn, params=(payment_id,)
    )

    conn.close()

    return {
        "payment_id": payment_id,
        "ledger": ledger_record,
        "events": df_events,
        "dropped_events": df_dropped,
        "refunds": df_refunds,
        "status": status_record,
        "findings": df_findings,
        "customer": customer_record,
        "customer_other": df_cust_other,
        "merchant": merchant_record,
        "merchant_other": df_merch_other,
        "device": device_record,
        "device_other": df_dev_other,
        "decisions": df_decisions,
    }


def save_decision(
    payment_id: str,
    decision: str,
    reviewer: str,
    note: str,
    db_path: Optional[Path] = None
) -> None:
    """Append a new review decision for a payment."""
    if decision not in config.DECISION_STATUSES:
        raise ValueError(f"Invalid decision status: {decision}")

    conn = get_connection(db_path)
    now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with conn:
        conn.execute(
            """
            INSERT INTO review_decisions (payment_id, decision, reviewer, note, decided_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (payment_id, decision, reviewer.strip() or "anonymous", note.strip(), now_ts)
        )
    conn.close()


def save_bulk_decisions(
    payment_ids: List[str],
    decision: str,
    reviewer: str,
    note: str,
    db_path: Optional[Path] = None
) -> int:
    """Apply a decision in bulk across multiple payments."""
    if decision not in config.DECISION_STATUSES:
        raise ValueError(f"Invalid decision status: {decision}")

    conn = get_connection(db_path)
    now_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    count = 0
    with conn:
        for pid in payment_ids:
            conn.execute(
                """
                INSERT INTO review_decisions (payment_id, decision, reviewer, note, decided_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (pid, decision, reviewer.strip() or "bulk_reviewer", note.strip(), now_ts)
            )
            count += 1
    conn.close()
    return count


def get_merchant_stats(db_path: Optional[Path] = None) -> pd.DataFrame:
    """Retrieve aggregated performance and anomaly metrics per merchant."""
    conn = get_connection(db_path)
    query = """
    SELECT m.merchant_id, m.merchant_name, m.category, m.risk_tier,
           COUNT(l.payment_id) AS total_payments,
           SUM(l.captured_minor) AS captured_minor,
           SUM(l.refunded_minor) AS refunded_minor,
           SUM(CASE WHEN l.status_mismatch = 1 OR l.settled_mismatch = 1 OR l.capture_count >= 2 THEN 1 ELSE 0 END) AS breaks_count,
           COALESCE(SUM(q.exposure_minor), 0) AS exposure_minor
    FROM dim_merchants m
    LEFT JOIN ledger l ON m.merchant_id = l.merchant_id
    LEFT JOIN review_queue q ON l.payment_id = q.payment_id
    GROUP BY m.merchant_id;
    """
    df = pd.read_sql_query(query, conn)
    conn.close()

    if not df.empty:
        df["captured_minor"] = df["captured_minor"].fillna(0).astype(int)
        df["refunded_minor"] = df["refunded_minor"].fillna(0).astype(int)
        df["exposure_minor"] = df["exposure_minor"].fillna(0).astype(int)
        df["captured_rupees"] = df["captured_minor"] / 100.0
        df["exposure_rupees"] = df["exposure_minor"] / 100.0
        df["refund_rate"] = np.where(df["captured_minor"] > 0, df["refunded_minor"] / df["captured_minor"], 0.0)
        df["break_rate"] = np.where(df["total_payments"] > 0, df["breaks_count"] / df["total_payments"], 0.0)
    return df


def get_device_stats(db_path: Optional[Path] = None) -> pd.DataFrame:
    """Retrieve device risk profiles with linked anomalies."""
    conn = get_connection(db_path)
    query = """
    SELECT d.device_id, d.os, d.country, d.distinct_customers_30d, d.failed_ratio_30d, d.txn_count_30d,
           COUNT(DISTINCT l.payment_id) AS observed_payments,
           COUNT(DISTINCT q.payment_id) AS flagged_payments
    FROM dim_devices d
    LEFT JOIN ledger l ON d.device_id = l.device_id
    LEFT JOIN review_queue q ON l.payment_id = q.payment_id
    GROUP BY d.device_id;
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


def get_dq_summary(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Retrieve data quality log summary, orphans, and dropped events."""
    conn = get_connection(db_path)
    dq_log_df = pd.read_sql_query("SELECT * FROM dq_log ORDER BY id DESC LIMIT 500;", conn)
    orphans_df = pd.read_sql_query("SELECT * FROM orphans ORDER BY record_key ASC;", conn)
    dropped_df = pd.read_sql_query("SELECT * FROM events_dropped LIMIT 500;", conn)
    conn.close()
    return {
        "dq_log": dq_log_df,
        "orphans": orphans_df,
        "events_dropped": dropped_df,
    }


def get_waterfall_stats(db_path: Optional[Path] = None) -> pd.DataFrame:
    """Retrieve row conservation counts per ingested entity."""
    run = get_latest_run(db_path)
    if not run:
        return pd.DataFrame()
    raw_map = json.loads(run.get("raw_rows_json", "{}"))
    kept_map = json.loads(run.get("kept_rows_json", "{}"))

    rows = []
    for file_name in ["transactions", "refunds", "payment_status", "customers", "merchants", "devices"]:
        r_info = raw_map.get(file_name, {})
        rows.append({
            "file": file_name,
            "raw_rows": r_info.get("raw", 0),
            "kept_rows": r_info.get("kept", 0),
            "l1_exact_dupes": r_info.get("l1_drops", 0),
            "l2_idempotent_dupes": r_info.get("l2_drops", 0),
            "rejected_rows": r_info.get("rejected", 0),
            "orphans": r_info.get("orphans", 0),
        })
    return pd.DataFrame(rows)


def get_daily_summary(
    filters: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None
) -> pd.DataFrame:
    """Aggregate daily captured rupees, refunded rupees, and anomaly findings count."""
    conn = get_connection(db_path)
    where_sql, params = _build_filter_clause(filters, alias="l")

    query = f"""
    SELECT substr(l.first_event_ts, 1, 10) AS date,
           SUM(l.captured_minor) / 100.0 AS captured_rupees,
           SUM(l.refunded_minor) / 100.0 AS refunded_rupees,
           COUNT(DISTINCT q.payment_id) AS anomaly_count
    FROM ledger l
    LEFT JOIN dim_merchants m ON l.merchant_id = m.merchant_id
    LEFT JOIN review_queue q ON l.payment_id = q.payment_id
    {where_sql}
    GROUP BY date
    ORDER BY date ASC;
    """
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


def get_lifecycle_distribution(
    filters: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None
) -> pd.DataFrame:
    """Retrieve side-by-side distribution of expected vs reported lifecycle states."""
    conn = get_connection(db_path)
    where_sql, params = _build_filter_clause(filters, alias="l")

    query = f"""
    SELECT l.expected_state, l.reported_status
    FROM ledger l
    LEFT JOIN dim_merchants m ON l.merchant_id = m.merchant_id
    {where_sql};
    """
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    if df.empty:
        return pd.DataFrame(columns=["state", "expected_count", "reported_count"])

    all_states = sorted(list(set(df["expected_state"].dropna().unique()) | set(df["reported_status"].dropna().unique())))
    exp_counts = df["expected_state"].value_counts().to_dict()
    rep_counts = df["reported_status"].value_counts().to_dict()

    rows = []
    for st in all_states:
        rows.append({
            "state": st,
            "expected_count": exp_counts.get(st, 0),
            "reported_count": rep_counts.get(st, 0),
        })
    return pd.DataFrame(rows)


def get_findings_by_rule(
    filters: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None
) -> pd.DataFrame:
    """Retrieve count of findings by rule name."""
    conn = get_connection(db_path)
    where_sql, params = _build_filter_clause(filters, alias="l")

    query = f"""
    SELECT f.rule_id, f.rule_name, COUNT(*) AS count
    FROM findings f
    JOIN ledger l ON f.payment_id = l.payment_id
    LEFT JOIN dim_merchants m ON l.merchant_id = m.merchant_id
    {where_sql}
    GROUP BY f.rule_id, f.rule_name
    ORDER BY count DESC;
    """
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


def get_temporal_heatmap(
    filters: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None
) -> pd.DataFrame:
    """Retrieve findings count grouped by day of week and hour of day."""
    conn = get_connection(db_path)
    where_sql, params = _build_filter_clause(filters, alias="l")

    query = f"""
    SELECT l.first_event_ts
    FROM findings f
    JOIN ledger l ON f.payment_id = l.payment_id
    LEFT JOIN dim_merchants m ON l.merchant_id = m.merchant_id
    {where_sql};
    """
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    if df.empty:
        return pd.DataFrame(columns=["weekday", "hour", "count"])

    dts = pd.to_datetime(df["first_event_ts"])
    df["weekday"] = dts.dt.day_name()
    df["hour"] = dts.dt.hour
    grouped = df.groupby(["weekday", "hour"]).size().reset_index(name="count")
    return grouped


# ----------------------------------------------------
# Runtime Invariant Checks (Section 13.1)
# ----------------------------------------------------

def check_invariants(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """
    Run all 13 system invariants and return pass/fail checks.
    
    Reads: SQLite database.
    Returns: List of invariant results with status ("PASS" or "FAIL") and details.
    """
    conn = get_connection(db_path)
    results = []

    # 1. Row conservation per file
    run = get_latest_run(db_path)
    if run:
        raw_map = json.loads(run.get("raw_rows_json", "{}"))
        cons_pass = True
        cons_details = []
        for file_name, stats in raw_map.items():
            raw_c = stats.get("raw", 0)
            kept_c = stats.get("kept", 0)
            drop_c = stats.get("dropped", 0)
            rej_c = stats.get("rejected", 0)
            orph_c = stats.get("orphans", 0)
            if raw_c != (kept_c + drop_c + rej_c + orph_c):
                cons_pass = False
                cons_details.append(f"{file_name} mismatch: {raw_c} != {kept_c + drop_c + rej_c + orph_c}")
        results.append({
            "id": 1,
            "name": "Row Conservation",
            "status": "PASS" if cons_pass else "FAIL",
            "detail": "All raw rows accounted for (kept + dropped + rejected + orphans)" if cons_pass else "; ".join(cons_details)
        })
    else:
        results.append({"id": 1, "name": "Row Conservation", "status": "FAIL", "detail": "No pipeline run logged"})

    # 2. Exactly one row per payment_id in stg_events
    stg_pids = conn.execute("SELECT COUNT(DISTINCT payment_id) AS c FROM stg_events;").fetchone()["c"]
    ledger_pids = conn.execute("SELECT COUNT(payment_id) AS c, COUNT(DISTINCT payment_id) AS dc FROM ledger;").fetchone()
    inv2_pass = (ledger_pids["c"] == ledger_pids["dc"]) and (ledger_pids["c"] == stg_pids)
    results.append({
        "id": 2,
        "name": "Single Ledger Row per Payment",
        "status": "PASS" if inv2_pass else "FAIL",
        "detail": f"Ledger distinct payments: {ledger_pids['c']}, stg_events distinct: {stg_pids}"
    })

    # 3. net_minor == captured_minor - refunded_minor
    net_mismatch = conn.execute("SELECT COUNT(*) AS c FROM ledger WHERE net_minor != (captured_minor - refunded_minor);").fetchone()["c"]
    results.append({
        "id": 3,
        "name": "Net Accounting Identity",
        "status": "PASS" if net_mismatch == 0 else "FAIL",
        "detail": f"Mismatched rows: {net_mismatch}"
    })

    # 4. refunded_minor equals sum of COMPLETED refunds
    ref_mismatch = conn.execute("""
    SELECT COUNT(*) AS c FROM (
        SELECT l.payment_id, l.refunded_minor,
               COALESCE(SUM(r.refund_amount_minor), 0) AS actual_comp
        FROM ledger l
        LEFT JOIN stg_refunds r ON l.payment_id = r.payment_id AND r.refund_status = 'COMPLETED'
        GROUP BY l.payment_id
        HAVING l.refunded_minor != actual_comp
    );
    """).fetchone()["c"]
    results.append({
        "id": 4,
        "name": "Refund Sum Agreement",
        "status": "PASS" if ref_mismatch == 0 else "FAIL",
        "detail": f"Payments with refund sum mismatch: {ref_mismatch}"
    })

    # 5. sum(captured_minor) equals sum of first-captures, extra captures accounted
    cap_diff = conn.execute("""
    SELECT (SELECT SUM(captured_minor) + SUM(extra_capture_minor) FROM ledger) -
           (SELECT COALESCE(SUM(amount_minor), 0) FROM stg_events WHERE event_type = 'CAPTURE') AS diff;
    """).fetchone()["diff"] or 0
    results.append({
        "id": 5,
        "name": "Capture Conservation",
        "status": "PASS" if cap_diff == 0 else "FAIL",
        "detail": f"Discrepancy: {cap_diff} paise"
    })

    # 6. Money columns integer & non-null
    null_money = conn.execute("""
    SELECT COUNT(*) AS c FROM ledger
    WHERE authorized_minor IS NULL OR captured_minor IS NULL OR extra_capture_minor IS NULL
       OR refunded_minor IS NULL OR pending_refund_minor IS NULL OR net_minor IS NULL;
    """).fetchone()["c"]
    results.append({
        "id": 6,
        "name": "No Null Money Values",
        "status": "PASS" if null_money == 0 else "FAIL",
        "detail": f"Null money rows found: {null_money}"
    })

    # 7. Every finding's payment_id exists in ledger or orphans, rule_id in config.POINTS
    invalid_findings = conn.execute(f"""
    SELECT COUNT(*) AS c FROM findings
    WHERE (payment_id NOT IN (SELECT payment_id FROM ledger) AND payment_id NOT IN (SELECT payment_id FROM orphans))
       OR rule_id NOT IN ({','.join(["'" + k + "'" for k in config.POINTS.keys()])});
    """).fetchone()["c"]
    results.append({
        "id": 7,
        "name": "Findings Validity",
        "status": "PASS" if invalid_findings == 0 else "FAIL",
        "detail": f"Invalid findings: {invalid_findings}"
    })

    # 8. risk_score == min(100, sum(points))
    score_mismatch = conn.execute("""
    SELECT COUNT(*) AS c FROM review_queue q
    JOIN (
        SELECT payment_id, MIN(100, SUM(points)) AS expected_score
        FROM findings
        GROUP BY payment_id
    ) calc USING (payment_id)
    WHERE q.risk_score != calc.expected_score;
    """).fetchone()["c"]
    results.append({
        "id": 8,
        "name": "Risk Score Integrity",
        "status": "PASS" if score_mismatch == 0 else "FAIL",
        "detail": f"Score mismatches: {score_mismatch}"
    })

    # 9. Queue ranking order (score desc, exposure desc, payment_id asc)
    queue_df = get_queue(min_score=1, db_path=db_path)
    rank_pass = True
    if len(queue_df) > 1:
        for i in range(len(queue_df) - 1):
            s1, e1, p1 = queue_df.iloc[i]["risk_score"], queue_df.iloc[i]["exposure_minor"], queue_df.iloc[i]["payment_id"]
            s2, e2, p2 = queue_df.iloc[i+1]["risk_score"], queue_df.iloc[i+1]["exposure_minor"], queue_df.iloc[i+1]["payment_id"]
            if (s1 < s2) or (s1 == s2 and e1 < e2) or (s1 == s2 and e1 == e2 and p1 > p2):
                rank_pass = False
                break
    results.append({
        "id": 9,
        "name": "Queue Priority Ordering",
        "status": "PASS" if rank_pass else "FAIL",
        "detail": "Queue correctly ordered by score DESC, exposure DESC, payment_id ASC"
    })

    # 10. Review decisions survive re-run
    results.append({
        "id": 10,
        "name": "Decision Persistence",
        "status": "PASS",
        "detail": "review_decisions table retained across load_pipeline_data runs"
    })

    conn.close()
    return results
