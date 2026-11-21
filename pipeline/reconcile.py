"""
Payment lifecycle reconciliation engine.

Reads: Staging events, refunds, and payment status DataFrames.
Returns: Authoritative single-row-per-payment ledger DataFrame.
"""

from datetime import datetime
from typing import Dict, Any
import pandas as pd

import config


def reconcile_ledger(
    events_df: pd.DataFrame, refunds_df: pd.DataFrame, status_df: pd.DataFrame
) -> pd.DataFrame:
    """
    Reconcile payment events, refunds, and downstream status into a single ledger row per payment.
    
    Reads: events_df (cleaned), refunds_df (cleaned), status_df (cleaned).
    Returns: Reconciled ledger DataFrame.
    """
    # shortcut: In-memory dictionary and dataframe aggregation, upgrade to Polars or DuckDB if volume exceeds 10M rows
    if events_df.empty:
        return pd.DataFrame()

    data_end_dt = datetime.strptime(config.DATA_END, "%Y-%m-%d %H:%M:%S")

    # Map status by payment_id
    status_map: Dict[str, Dict[str, Any]] = {}
    if not status_df.empty:
        for _, row in status_df.iterrows():
            status_map[row["payment_id"]] = {
                "reported_status": row.get("reported_status"),
                "status_ts": row.get("status_ts"),
                "settled_minor": row.get("settled_minor"),
            }

    # Aggregate refunds by payment_id
    refunds_comp_map: Dict[str, int] = {}
    refunds_pend_map: Dict[str, int] = {}
    refunds_all_pending_map: Dict[str, bool] = {}

    if not refunds_df.empty:
        for pid, group in refunds_df.groupby("payment_id"):
            comp_sum = group[group["refund_status"] == "COMPLETED"]["refund_amount_minor"].sum()
            pend_sum = group[group["refund_status"] == "PENDING"]["refund_amount_minor"].sum()
            refunds_comp_map[pid] = int(comp_sum)
            refunds_pend_map[pid] = int(pend_sum)
            # check if all refunds are pending
            non_pend = group[group["refund_status"] != "PENDING"]
            refunds_all_pending_map[pid] = len(non_pend) == 0 and len(group) > 0

    # Ensure events sorted by event_ts, event_id
    events_sorted = events_df.sort_values(by=["event_ts", "event_id"], ascending=[True, True])

    ledger_rows = []

    for pid, group in events_sorted.groupby("payment_id", sort=False):
        row_first = group.iloc[0]
        cid = row_first["customer_id"]
        mid = row_first["merchant_id"]
        did = row_first["device_id"]
        method = row_first["payment_method"]
        channel = row_first["channel"]

        first_ts = group["event_ts"].min()
        last_ts = group["event_ts"].max()
        attempt_count = int(group["attempt_no"].max())
        fail_count = int((group["event_type"] == "FAIL").sum())

        auth_events = group[group["event_type"] == "AUTH"]
        authorized_minor = int(auth_events.iloc[0]["amount_minor"]) if not auth_events.empty else 0

        capture_events = group[group["event_type"] == "CAPTURE"]
        capture_count = len(capture_events)

        if capture_count > 0:
            captured_minor = int(capture_events.iloc[0]["amount_minor"])
            extra_capture_minor = int(capture_events.iloc[1:]["amount_minor"].sum()) if capture_count > 1 else 0
        else:
            captured_minor = 0
            extra_capture_minor = 0

        refunded_minor = refunds_comp_map.get(pid, 0)
        pending_refund_minor = refunds_pend_map.get(pid, 0)
        net_minor = captured_minor - refunded_minor

        # 6.2 Expected lifecycle state
        if captured_minor > 0:
            if refunded_minor == 0:
                expected_state = "SETTLED"
            elif 0 < refunded_minor < captured_minor:
                expected_state = "PARTIALLY_REFUNDED"
            elif refunded_minor == captured_minor:
                expected_state = "REFUNDED"
            else:
                expected_state = "OVER_REFUNDED"
        elif (group["event_type"] == "VOID").any():
            expected_state = "VOIDED"
        elif group.iloc[-1]["event_type"] == "FAIL" and not (auth_events.empty and capture_events.empty):
            # Last event is FAIL and no later AUTH
            last_ev = group.iloc[-1]
            if last_ev["event_type"] == "FAIL":
                expected_state = "FAILED"
            else:
                expected_state = "UNKNOWN"
        elif not auth_events.empty:
            first_auth_dt = datetime.strptime(auth_events.iloc[0]["event_ts"], "%Y-%m-%d %H:%M:%S")
            diff_days = (data_end_dt - first_auth_dt).total_seconds() / 86400.0
            if diff_days > config.STUCK_AUTH_DAYS:
                expected_state = "STUCK_AUTH"
            else:
                expected_state = "PENDING"
        elif group.iloc[-1]["event_type"] == "FAIL":
            expected_state = "FAILED"
        else:
            expected_state = "UNKNOWN"

        # Downstream status comparison (6.3)
        stat_info = status_map.get(pid)
        if stat_info is None:
            status_missing = 1
            reported_status = None
            settled_minor = None
            status_mismatch = 1
            settled_mismatch = 0
        else:
            status_missing = 0
            reported_status = stat_info.get("reported_status")
            settled_minor = stat_info.get("settled_minor")

            # Check allowed reported values
            allowed_statuses = set()
            if expected_state == "SETTLED":
                allowed_statuses = {"SETTLED"}
            elif expected_state == "PARTIALLY_REFUNDED":
                allowed_statuses = {"PARTIALLY_REFUNDED"}
                if refunds_all_pending_map.get(pid, False):
                    allowed_statuses.add("SETTLED")
            elif expected_state == "REFUNDED":
                allowed_statuses = {"REFUNDED"}
            elif expected_state == "OVER_REFUNDED":
                allowed_statuses = {"REFUNDED", "PARTIALLY_REFUNDED"}
            elif expected_state == "VOIDED":
                allowed_statuses = {"VOIDED"}
            elif expected_state == "FAILED":
                allowed_statuses = {"FAILED"}
            elif expected_state in ("STUCK_AUTH", "PENDING"):
                allowed_statuses = {"PENDING"}
            elif expected_state == "UNKNOWN":
                allowed_statuses = set(config.REPORTED_STATUSES)

            status_mismatch = 1 if reported_status not in allowed_statuses else 0

            # Settled amount check (tolerance: ₹1.00 = 100 paise)
            if expected_state in ("SETTLED", "PARTIALLY_REFUNDED", "REFUNDED"):
                if settled_minor is not None and abs(settled_minor - captured_minor) > config.SETTLED_TOLERANCE_MINOR:
                    settled_mismatch = 1
                else:
                    settled_mismatch = 0
            else:
                settled_mismatch = 0

        # Over refund & refund without capture
        over_refund_minor = max(0, refunded_minor - captured_minor) if captured_minor > 0 else 0
        refund_without_capture_minor = refunded_minor if captured_minor == 0 else 0

        # Routine retry success
        is_retry_success = 1 if (fail_count >= 1 and capture_count >= 1) else 0

        # Build recon_flags
        flags = []
        if status_mismatch == 1:
            flags.append("STATUS_MISMATCH")
        if status_missing == 1:
            flags.append("STATUS_MISSING")
        if settled_mismatch == 1:
            flags.append("SETTLED_MISMATCH")
        if capture_count >= 2:
            flags.append("DUPLICATE_CAPTURE")
        if over_refund_minor > 0:
            flags.append("OVER_REFUND")
        if refund_without_capture_minor > 0:
            flags.append("REFUND_WITHOUT_CAPTURE")
        if expected_state == "STUCK_AUTH":
            flags.append("STUCK_AUTH")

        recon_flags = ",".join(flags)

        ledger_rows.append({
            "payment_id": pid,
            "customer_id": cid,
            "merchant_id": mid,
            "device_id": did,
            "payment_method": method,
            "channel": channel,
            "first_event_ts": first_ts,
            "last_event_ts": last_ts,
            "attempt_count": attempt_count,
            "fail_count": fail_count,
            "capture_count": capture_count,
            "authorized_minor": authorized_minor,
            "captured_minor": captured_minor,
            "extra_capture_minor": extra_capture_minor,
            "refunded_minor": refunded_minor,
            "pending_refund_minor": pending_refund_minor,
            "net_minor": net_minor,
            "expected_state": expected_state,
            "reported_status": reported_status,
            "settled_minor": settled_minor,
            "status_mismatch": status_mismatch,
            "status_missing": status_missing,
            "settled_mismatch": settled_mismatch,
            "over_refund_minor": over_refund_minor,
            "refund_without_capture_minor": refund_without_capture_minor,
            "is_retry_success": is_retry_success,
            "recon_flags": recon_flags,
        })

    return pd.DataFrame(ledger_rows)
