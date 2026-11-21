"""
Data cleaning, validation, standardisation, and deduplication engine.

Reads: Raw CSV files from data/raw/.
Returns: Cleaned staging DataFrames, dq_log, orphans, and events_dropped.
"""

from decimal import Decimal, InvalidOperation
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
import pandas as pd

import config


def _clean_str_id(val: Any) -> Optional[str]:
    """Strip whitespace and convert to uppercase. Return None if empty."""
    if val is None or pd.isna(val):
        return None
    s = str(val).strip().upper()
    return s if s else None


def _parse_timestamp(val: Any) -> Optional[str]:
    """
    Parse a timestamp string using only explicit allowed formats.
    
    Returns formatted UTC ISO string YYYY-MM-DD HH:MM:SS or None if unparseable.
    """
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.upper() == "N/A" or s.upper() == "NULL":
        return None

    for fmt in config.ALLOWED_TIMESTAMP_FORMATS:
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None


def _parse_amount_to_minor(val: Any) -> Optional[int]:
    """
    Convert rupee text amount to integer paise (minor units) using Decimal.
    
    Returns integer paise or None if invalid.
    """
    if val is None or pd.isna(val):
        return None
    s = str(val).strip().replace("₹", "").replace(",", "")
    try:
        dec = Decimal(s)
        paise = int(round(dec * 100))
        return paise
    except (InvalidOperation, ValueError):
        return None


def clean_customers(raw_df: pd.DataFrame, dq_log: List[Dict[str, Any]]) -> Tuple[pd.DataFrame, int, int]:
    """Clean and standardize customers dimension dataset."""
    cleaned_rows = []
    rejected_count = 0

    for idx, row in raw_df.iterrows():
        raw_row_num = idx + 2
        cid = _clean_str_id(row.get("customer_id"))
        fn = str(row.get("full_name", "")).strip()
        country = _clean_str_id(row.get("country")) or "IN"
        city = str(row.get("home_city", "")).strip()
        signup_d = str(row.get("signup_date", "")).strip()
        kyc = _clean_str_id(row.get("kyc_tier"))

        if not cid:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_CUSTOMERS", "rule": "MISSING_ID", "entity": "customers",
                "record_key": f"ROW_{raw_row_num}", "action": "REJECTED",
                "detail": "Customer missing customer_id"
            })
            continue

        if kyc not in config.CUSTOMER_KYC_TIERS:
            kyc = "BASIC"
            dq_log.append({
                "step": "CLEAN_CUSTOMERS", "rule": "INVALID_KYC", "entity": "customers",
                "record_key": cid, "action": "STANDARDIZED",
                "detail": f"Invalid KYC tier defaulted to BASIC"
            })

        cleaned_rows.append({
            "customer_id": cid,
            "full_name": fn,
            "country": country,
            "home_city": city,
            "signup_date": signup_d,
            "kyc_tier": kyc
        })

    out_df = pd.DataFrame(cleaned_rows).drop_duplicates(subset=["customer_id"])
    return out_df, rejected_count, 0


def clean_merchants(raw_df: pd.DataFrame, dq_log: List[Dict[str, Any]]) -> Tuple[pd.DataFrame, int, int]:
    """Clean and standardize merchants dimension dataset."""
    cleaned_rows = []
    rejected_count = 0

    for idx, row in raw_df.iterrows():
        raw_row_num = idx + 2
        mid = _clean_str_id(row.get("merchant_id"))
        mname = str(row.get("merchant_name", "")).strip()
        cat = _clean_str_id(row.get("category"))
        country = _clean_str_id(row.get("country")) or "IN"
        risk = _clean_str_id(row.get("risk_tier"))
        onboard = str(row.get("onboarded_date", "")).strip()
        avg_minor = _parse_amount_to_minor(row.get("avg_ticket_rupees"))

        if not mid:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_MERCHANTS", "rule": "MISSING_ID", "entity": "merchants",
                "record_key": f"ROW_{raw_row_num}", "action": "REJECTED",
                "detail": "Merchant missing merchant_id"
            })
            continue

        if cat not in config.MERCHANT_CATEGORIES:
            cat = "OTHER"
        if risk not in config.MERCHANT_RISK_TIERS:
            risk = "MEDIUM"
        if avg_minor is None or avg_minor <= 0:
            avg_minor = 100000

        cleaned_rows.append({
            "merchant_id": mid,
            "merchant_name": mname,
            "category": cat,
            "country": country,
            "risk_tier": risk,
            "onboarded_date": onboard,
            "avg_ticket_minor": avg_minor
        })

    out_df = pd.DataFrame(cleaned_rows).drop_duplicates(subset=["merchant_id"])
    return out_df, rejected_count, 0


def clean_devices(raw_df: pd.DataFrame, dq_log: List[Dict[str, Any]]) -> Tuple[pd.DataFrame, int, int]:
    """Clean and standardize devices dimension dataset."""
    cleaned_rows = []
    rejected_count = 0

    for idx, row in raw_df.iterrows():
        raw_row_num = idx + 2
        did = _clean_str_id(row.get("device_id"))
        fs = _parse_timestamp(row.get("first_seen")) or "2026-01-01 00:00:00"
        
        try:
            cust_count = int(row.get("distinct_customers_30d", 1))
        except (ValueError, TypeError):
            cust_count = 1

        try:
            card_count = int(row.get("distinct_cards_30d", 1))
        except (ValueError, TypeError):
            card_count = 1

        try:
            tx_count = int(row.get("txn_count_30d", 1))
        except (ValueError, TypeError):
            tx_count = 1

        try:
            fail_rat = float(row.get("failed_ratio_30d", 0.0))
        except (ValueError, TypeError):
            fail_rat = 0.0

        os_val = str(row.get("os", "Android")).strip()
        country = _clean_str_id(row.get("country")) or "IN"

        if not did:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_DEVICES", "rule": "MISSING_ID", "entity": "device_summary",
                "record_key": f"ROW_{raw_row_num}", "action": "REJECTED",
                "detail": "Device missing device_id"
            })
            continue

        cleaned_rows.append({
            "device_id": did,
            "first_seen": fs,
            "distinct_customers_30d": cust_count,
            "distinct_cards_30d": card_count,
            "txn_count_30d": tx_count,
            "failed_ratio_30d": fail_rat,
            "os": os_val,
            "country": country
        })

    out_df = pd.DataFrame(cleaned_rows).drop_duplicates(subset=["device_id"])
    return out_df, rejected_count, 0


def clean_events(
    raw_df: pd.DataFrame, dq_log: List[Dict[str, Any]]
) -> Tuple[pd.DataFrame, pd.DataFrame, int, int, int]:
    """
    Clean, validate, and deduplicate transaction events across 3 deduplication tiers.
    
    Returns: (stg_events, events_dropped, l1_drops, l2_drops, rejected_count)
    """
    parsed_rows = []
    rejected_count = 0

    for idx, row in raw_df.iterrows():
        raw_row_num = idx + 2
        eid = _clean_str_id(row.get("event_id"))
        pid = _clean_str_id(row.get("payment_id"))
        etype = _clean_str_id(row.get("event_type"))
        
        try:
            att_no = int(row.get("attempt_no", 1))
        except (ValueError, TypeError):
            att_no = 1

        ts_str = _parse_timestamp(row.get("event_ts"))
        cid = _clean_str_id(row.get("customer_id"))
        mid = _clean_str_id(row.get("merchant_id"))
        amt_minor = _parse_amount_to_minor(row.get("amount"))
        curr = _clean_str_id(row.get("currency"))
        idem = _clean_str_id(row.get("idempotency_key"))
        did = _clean_str_id(row.get("device_id"))
        method = _clean_str_id(row.get("payment_method"))
        channel = _clean_str_id(row.get("channel"))
        source_sys = _clean_str_id(row.get("source_system"))

        # Rejection validation checks
        if not eid or not pid:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_EVENTS", "rule": "MISSING_PRIMARY_KEY", "entity": "transactions",
                "record_key": f"ROW_{raw_row_num}", "action": "REJECTED",
                "detail": f"Missing event_id ({eid}) or payment_id ({pid})"
            })
            continue

        if ts_str is None:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_EVENTS", "rule": "INVALID_TIMESTAMP", "entity": "transactions",
                "record_key": eid, "action": "REJECTED",
                "detail": f"Unparseable event timestamp: {row.get('event_ts')}"
            })
            continue

        if amt_minor is None or amt_minor <= 0:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_EVENTS", "rule": "NON_POSITIVE_AMOUNT", "entity": "transactions",
                "record_key": eid, "action": "REJECTED",
                "detail": f"Invalid amount: {row.get('amount')}"
            })
            continue

        if curr != "INR":
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_EVENTS", "rule": "INVALID_CURRENCY", "entity": "transactions",
                "record_key": eid, "action": "REJECTED",
                "detail": f"Currency not INR: {curr}"
            })
            continue

        if etype not in config.EVENT_TYPES:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_EVENTS", "rule": "INVALID_EVENT_TYPE", "entity": "transactions",
                "record_key": eid, "action": "REJECTED",
                "detail": f"Invalid event_type: {etype}"
            })
            continue

        if not cid:
            cid = "UNKNOWN_CUSTOMER"
        if not idem:
            idem = f"AUTO_IDEM_{eid}"
        if method not in config.PAYMENT_METHODS:
            method = "CARD"
        if channel not in config.CHANNELS:
            channel = "WEB"
        if source_sys not in config.SOURCE_SYSTEMS:
            source_sys = "GATEWAY"

        parsed_rows.append({
            "event_id": eid,
            "payment_id": pid,
            "event_type": etype,
            "attempt_no": att_no,
            "event_ts": ts_str,
            "customer_id": cid,
            "merchant_id": mid,
            "amount_minor": amt_minor,
            "idempotency_key": idem,
            "device_id": did,
            "payment_method": method,
            "channel": channel,
            "source_system": source_sys,
            "source_row": raw_row_num
        })

    # Missing merchant_id imputation (5.2):
    # Fill from another event of the same payment_id if exactly one distinct non-null value exists;
    # otherwise set UNKNOWN_MERCHANT, log, and keep the row.
    pid_merchant_map: Dict[str, Set[str]] = {}
    for r in parsed_rows:
        pid = r["payment_id"]
        mid = r["merchant_id"]
        if mid:
            pid_merchant_map.setdefault(pid, set()).add(mid)

    for r in parsed_rows:
        if not r["merchant_id"]:
            pid = r["payment_id"]
            mids = pid_merchant_map.get(pid, set())
            if len(mids) == 1:
                assigned = next(iter(mids))
            else:
                assigned = "UNKNOWN_MERCHANT"
            r["merchant_id"] = assigned
            dq_log.append({
                "step": "CLEAN_EVENTS", "rule": "IMPUTE_MERCHANT", "entity": "transactions",
                "record_key": r["event_id"], "action": "IMPUTED",
                "detail": f"Imputed missing merchant_id with {assigned}"
            })

    temp_df = pd.DataFrame(parsed_rows)
    if temp_df.empty:
        return pd.DataFrame(), pd.DataFrame(), 0, 0, rejected_count

    # Deduplication sorting: earliest event_ts, tie-break lowest event_id
    temp_df["dt_sort"] = pd.to_datetime(temp_df["event_ts"])
    temp_df = temp_df.sort_values(by=["dt_sort", "event_id"], ascending=[True, True]).reset_index(drop=True)

    dropped_events: List[Dict[str, Any]] = []
    kept_events: List[Dict[str, Any]] = []

    # 5.3 Deduplication:
    # L1: Same event_id, or identical on (payment_id, event_type, attempt_no, event_ts, amount_minor)
    seen_event_ids: Dict[str, str] = {}
    seen_l1_signatures: Dict[Tuple, str] = {}

    # L2: Same idempotency_key + payment_id + event_type within 24h
    seen_l2_keys: Dict[Tuple, List[Tuple[datetime, str]]] = {}

    l1_drop_count = 0
    l2_drop_count = 0

    for _, row in temp_df.iterrows():
        eid = row["event_id"]
        pid = row["payment_id"]
        etype = row["event_type"]
        att = row["attempt_no"]
        ts_dt = row["dt_sort"]
        ts_str = row["event_ts"]
        amt = row["amount_minor"]
        idem = row["idempotency_key"]

        # Check L1 exact duplicate
        l1_sig = (pid, etype, att, ts_str, amt)
        if eid in seen_event_ids:
            kept_eid = seen_event_ids[eid]
            dropped_events.append({
                "event_id": eid, "payment_id": pid,
                "drop_reason": "EXACT_DUPLICATE", "kept_event_id": kept_eid
            })
            dq_log.append({
                "step": "DEDUPE", "rule": "L1_EXACT_DUPLICATE", "entity": "transactions",
                "record_key": eid, "action": "DROPPED",
                "detail": f"Exact duplicate event_id matching {kept_eid}"
            })
            l1_drop_count += 1
            continue

        if l1_sig in seen_l1_signatures:
            kept_eid = seen_l1_signatures[l1_sig]
            dropped_events.append({
                "event_id": eid, "payment_id": pid,
                "drop_reason": "EXACT_DUPLICATE", "kept_event_id": kept_eid
            })
            dq_log.append({
                "step": "DEDUPE", "rule": "L1_EXACT_DUPLICATE", "entity": "transactions",
                "record_key": eid, "action": "DROPPED",
                "detail": f"Identical event tuple matching {kept_eid}"
            })
            l1_drop_count += 1
            continue

        # Check L2 Idempotent re-delivery (same idempotency_key + payment_id + event_type, within 24 h)
        l2_sig = (idem, pid, etype)
        is_l2_dupe = False
        if l2_sig in seen_l2_keys:
            for prev_dt, prev_eid in seen_l2_keys[l2_sig]:
                diff_hours = abs((ts_dt - prev_dt).total_seconds()) / 3600.0
                if diff_hours <= config.IDEMPOTENT_WINDOW_HOURS:
                    dropped_events.append({
                        "event_id": eid, "payment_id": pid,
                        "drop_reason": "IDEMPOTENT_REDELIVERY", "kept_event_id": prev_eid
                    })
                    dq_log.append({
                        "step": "DEDUPE", "rule": "L2_IDEMPOTENT_REDELIVERY", "entity": "transactions",
                        "record_key": eid, "action": "DROPPED",
                        "detail": f"Idempotent redelivery matching {prev_eid} within {diff_hours:.1f}h"
                    })
                    l2_drop_count += 1
                    is_l2_dupe = True
                    break

        if is_l2_dupe:
            continue

        # Valid kept event
        seen_event_ids[eid] = eid
        seen_l1_signatures[l1_sig] = eid
        if l2_sig not in seen_l2_keys:
            seen_l2_keys[l2_sig] = []
        seen_l2_keys[l2_sig].append((ts_dt, eid))

        clean_row = dict(row)
        clean_row.pop("dt_sort", None)
        kept_events.append(clean_row)

    stg_events = pd.DataFrame(kept_events)
    events_dropped_df = pd.DataFrame(dropped_events)
    return stg_events, events_dropped_df, l1_drop_count, l2_drop_count, rejected_count


def clean_refunds(
    raw_df: pd.DataFrame, valid_payment_ids: Set[str], dq_log: List[Dict[str, Any]]
) -> Tuple[pd.DataFrame, pd.DataFrame, int]:
    """Clean refunds, validate, and identify orphans."""
    cleaned_rows = []
    orphan_rows = []
    rejected_count = 0

    for idx, row in raw_df.iterrows():
        raw_row_num = idx + 2
        rid = _clean_str_id(row.get("refund_id"))
        pid = _clean_str_id(row.get("payment_id"))
        ts_str = _parse_timestamp(row.get("refund_ts"))
        amt_minor = _parse_amount_to_minor(row.get("refund_amount"))
        reason = _clean_str_id(row.get("reason_code"))
        st = _clean_str_id(row.get("refund_status"))
        actor = _clean_str_id(row.get("initiated_by"))

        if not rid or not pid:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_REFUNDS", "rule": "MISSING_PRIMARY_KEY", "entity": "refunds",
                "record_key": f"ROW_{raw_row_num}", "action": "REJECTED",
                "detail": f"Missing refund_id ({rid}) or payment_id ({pid})"
            })
            continue

        if ts_str is None:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_REFUNDS", "rule": "INVALID_TIMESTAMP", "entity": "refunds",
                "record_key": rid, "action": "REJECTED",
                "detail": f"Unparseable refund timestamp: {row.get('refund_ts')}"
            })
            continue

        if amt_minor is None or amt_minor <= 0:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_REFUNDS", "rule": "NON_POSITIVE_AMOUNT", "entity": "refunds",
                "record_key": rid, "action": "REJECTED",
                "detail": f"Invalid refund amount: {row.get('refund_amount')}"
            })
            continue

        if st not in config.REFUND_STATUSES:
            st = "PENDING"
        if not reason or reason not in config.REFUND_REASONS:
            reason = "UNSPECIFIED"
        if actor not in config.INITIATED_BY:
            actor = "CUSTOMER"

        # Check for orphan
        if pid not in valid_payment_ids:
            orphan_rows.append({
                "source": "refunds",
                "record_key": rid,
                "payment_id": pid,
                "detail": f"Refund of {amt_minor} paise for unknown payment {pid}"
            })
            dq_log.append({
                "step": "ORPHAN_CHECK", "rule": "ORPHAN_REFUND", "entity": "refunds",
                "record_key": rid, "action": "MOVED_TO_ORPHANS",
                "detail": f"Payment ID {pid} absent from cleaned transaction events"
            })
            continue

        cleaned_rows.append({
            "refund_id": rid,
            "payment_id": pid,
            "refund_ts": ts_str,
            "refund_amount_minor": amt_minor,
            "reason_code": reason,
            "refund_status": st,
            "initiated_by": actor,
            "source_row": raw_row_num
        })

    stg_refunds = pd.DataFrame(cleaned_rows).drop_duplicates(subset=["refund_id"])
    orphans_df = pd.DataFrame(orphan_rows)
    return stg_refunds, orphans_df, rejected_count


def clean_payment_status(
    raw_df: pd.DataFrame, valid_payment_ids: Set[str], dq_log: List[Dict[str, Any]]
) -> Tuple[pd.DataFrame, pd.DataFrame, int]:
    """Clean payment status, validate, and identify orphans."""
    cleaned_rows = []
    orphan_rows = []
    rejected_count = 0

    for idx, row in raw_df.iterrows():
        raw_row_num = idx + 2
        pid = _clean_str_id(row.get("payment_id"))
        st = _clean_str_id(row.get("reported_status"))
        ts_str = _parse_timestamp(row.get("status_ts"))
        settled_minor = _parse_amount_to_minor(row.get("settled_amount"))

        if not pid:
            rejected_count += 1
            dq_log.append({
                "step": "CLEAN_STATUS", "rule": "MISSING_PRIMARY_KEY", "entity": "payment_status",
                "record_key": f"ROW_{raw_row_num}", "action": "REJECTED",
                "detail": "Missing payment_id in payment_status"
            })
            continue

        if ts_str is None:
            ts_str = config.DATA_END

        if st not in config.REPORTED_STATUSES:
            st = "PENDING"

        if settled_minor is None:
            settled_minor = 0

        # Check for orphan
        if pid not in valid_payment_ids:
            orphan_rows.append({
                "source": "payment_status",
                "record_key": pid,
                "payment_id": pid,
                "detail": f"Status {st} reported for unknown payment {pid}"
            })
            dq_log.append({
                "step": "ORPHAN_CHECK", "rule": "ORPHAN_STATUS", "entity": "payment_status",
                "record_key": pid, "action": "MOVED_TO_ORPHANS",
                "detail": f"Payment ID {pid} absent from cleaned transaction events"
            })
            continue

        cleaned_rows.append({
            "payment_id": pid,
            "reported_status": st,
            "status_ts": ts_str,
            "settled_minor": settled_minor,
            "source_row": raw_row_num
        })

    stg_status = pd.DataFrame(cleaned_rows).drop_duplicates(subset=["payment_id"])
    orphans_df = pd.DataFrame(orphan_rows)
    return stg_status, orphans_df, rejected_count


def clean_all(raw_dir: Any = None) -> Dict[str, Any]:
    """
    Clean all raw CSV files, enforcing standardisation, deduplication, and row conservation.
    
    Reads: CSV files in data/raw/.
    Returns: Dictionary of staging DataFrames, dq_log, orphans, events_dropped, and statistics.
    """
    if raw_dir is None:
        raw_dir = config.RAW_DIR
    raw_dir = Path(raw_dir)

    dq_log: List[Dict[str, Any]] = []

    # Read raw files
    df_raw_cust = pd.read_csv(raw_dir / "customers.csv", dtype=str)
    df_raw_merch = pd.read_csv(raw_dir / "merchants.csv", dtype=str)
    df_raw_dev = pd.read_csv(raw_dir / "device_summary.csv", dtype=str)
    df_raw_tx = pd.read_csv(raw_dir / "transactions.csv", dtype=str)
    df_raw_ref = pd.read_csv(raw_dir / "refunds.csv", dtype=str)
    df_raw_stat = pd.read_csv(raw_dir / "payment_status.csv", dtype=str)

    # Clean dimensions
    dim_cust, cust_rej, cust_drop = clean_customers(df_raw_cust, dq_log)
    dim_merch, merch_rej, merch_drop = clean_merchants(df_raw_merch, dq_log)
    dim_dev, dev_rej, dev_drop = clean_devices(df_raw_dev, dq_log)

    # Clean events
    stg_events, events_dropped, l1_drops, l2_drops, tx_rej = clean_events(df_raw_tx, dq_log)
    total_tx_drops = l1_drops + l2_drops

    # Extract valid payment IDs from cleaned events
    valid_pids = set(stg_events["payment_id"].unique()) if not stg_events.empty else set()

    # Clean refunds & status with orphan isolation
    stg_refunds, ref_orphans, ref_rej = clean_refunds(df_raw_ref, valid_pids, dq_log)
    stg_status, stat_orphans, stat_rej = clean_payment_status(df_raw_stat, valid_pids, dq_log)

    # Combine orphans
    all_orphans = pd.concat([ref_orphans, stat_orphans], ignore_index=True)

    # Convert dq_log to DataFrame with auto-increment ID
    dq_log_df = pd.DataFrame(dq_log)
    if not dq_log_df.empty:
        dq_log_df.insert(0, "id", range(1, len(dq_log_df) + 1))
    else:
        dq_log_df = pd.DataFrame(columns=["id", "step", "rule", "entity", "record_key", "action", "detail"])

    # Row conservation audit dictionary
    # raw_rows = kept_rows + dropped_duplicates + rejected_rows (+ orphans for refunds/status)
    row_conservation = {
        "transactions": {
            "raw": len(df_raw_tx),
            "kept": len(stg_events),
            "dropped": total_tx_drops,
            "rejected": tx_rej,
            "l1_drops": l1_drops,
            "l2_drops": l2_drops,
            "orphans": 0
        },
        "refunds": {
            "raw": len(df_raw_ref),
            "kept": len(stg_refunds),
            "dropped": 0,
            "rejected": ref_rej,
            "orphans": len(ref_orphans)
        },
        "payment_status": {
            "raw": len(df_raw_stat),
            "kept": len(stg_status),
            "dropped": 0,
            "rejected": stat_rej,
            "orphans": len(stat_orphans)
        },
        "customers": {
            "raw": len(df_raw_cust),
            "kept": len(dim_cust),
            "dropped": cust_drop,
            "rejected": cust_rej,
            "orphans": 0
        },
        "merchants": {
            "raw": len(df_raw_merch),
            "kept": len(dim_merch),
            "dropped": merch_drop,
            "rejected": merch_rej,
            "orphans": 0
        },
        "devices": {
            "raw": len(df_raw_dev),
            "kept": len(dim_dev),
            "dropped": dev_drop,
            "rejected": dev_rej,
            "orphans": 0
        },
    }

    return {
        "dim_customers": dim_cust,
        "dim_merchants": dim_merch,
        "dim_devices": dim_dev,
        "stg_events": stg_events,
        "events_dropped": events_dropped,
        "stg_refunds": stg_refunds,
        "stg_status": stg_status,
        "orphans": all_orphans,
        "dq_log": dq_log_df,
        "row_conservation": row_conservation,
    }
