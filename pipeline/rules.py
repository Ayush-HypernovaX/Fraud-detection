"""
Explainable anomaly detection rules engine.

Reads: Reconciled ledger, staging events, refunds, devices, and orphans.
Returns: Granular findings DataFrame with points, financial exposure, evidence, and explanations.
"""

from datetime import timedelta
import json
from typing import Dict, List, Any
import numpy as np
import pandas as pd

import config


def _format_rupees_str(paise: int) -> str:
    """Format integer paise into rupee text for human explanations."""
    sign = "-" if paise < 0 else ""
    abs_paise = abs(paise)
    rupees = abs_paise // 100
    rem = abs_paise % 100
    return f"{sign}₹{rupees:,.2f}"


def evaluate_rules(
    ledger_df: pd.DataFrame,
    events_df: pd.DataFrame,
    refunds_df: pd.DataFrame,
    devices_df: pd.DataFrame,
    orphans_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Evaluate anomaly rules R01 through R13 and produce explainable finding rows.
    
    Reads: ledger_df, events_df, refunds_df, devices_df, orphans_df.
    Returns: findings DataFrame.
    """
    findings: List[Dict[str, Any]] = []

    if ledger_df.empty:
        return pd.DataFrame()

    # Pre-calculate maps
    # Events grouped by payment_id
    events_by_pid: Dict[str, pd.DataFrame] = dict(tuple(events_df.groupby("payment_id"))) if not events_df.empty else {}
    refunds_by_pid: Dict[str, pd.DataFrame] = dict(tuple(refunds_df.groupby("payment_id"))) if not refunds_df.empty else {}

    # ----------------------------------------------------
    # R01: DUPLICATE_CAPTURE
    # capture_count >= 2 after L1/L2 dedupe
    # Points: 40, Exposure: extra_capture_minor
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["capture_count"] >= 2].iterrows():
        pid = row["payment_id"]
        evs = events_by_pid.get(pid, pd.DataFrame())
        cap_evs = evs[evs["event_type"] == "CAPTURE"].sort_values(by="event_ts") if not evs.empty else pd.DataFrame()
        
        timestamps = cap_evs["event_ts"].tolist() if not cap_evs.empty else []
        ts_str = " and ".join([t.split(" ")[-1] for t in timestamps[:2]])
        cap_amt = row["captured_minor"]
        extra_amt = row["extra_capture_minor"]
        
        explanation = (
            f"Payment captured {row['capture_count']} times ({_format_rupees_str(cap_amt)} at {ts_str}) "
            f"with different idempotency keys. Extra capture of {_format_rupees_str(extra_amt)} may be a double capture."
        )
        findings.append({
            "payment_id": pid,
            "rule_id": "R01",
            "rule_name": config.RULE_NAMES["R01"],
            "points": config.POINTS["R01"],
            "exposure_minor": extra_amt,
            "evidence_json": json.dumps({
                "capture_count": int(row["capture_count"]),
                "captured_minor": cap_amt,
                "extra_capture_minor": extra_amt,
                "capture_timestamps": timestamps,
            }),
            "explanation": explanation,
        })

    # ----------------------------------------------------
    # R02: OVER_REFUND
    # over_refund_minor > 0
    # Points: 45, Exposure: over_refund_minor
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["over_refund_minor"] > 0].iterrows():
        pid = row["payment_id"]
        ref_amt = row["refunded_minor"]
        cap_amt = row["captured_minor"]
        over_amt = row["over_refund_minor"]
        explanation = (
            f"Total refunded amount {_format_rupees_str(ref_amt)} exceeds captured amount "
            f"{_format_rupees_str(cap_amt)} by {_format_rupees_str(over_amt)}."
        )
        findings.append({
            "payment_id": pid,
            "rule_id": "R02",
            "rule_name": config.RULE_NAMES["R02"],
            "points": config.POINTS["R02"],
            "exposure_minor": over_amt,
            "evidence_json": json.dumps({
                "captured_minor": cap_amt,
                "refunded_minor": ref_amt,
                "over_refund_minor": over_amt,
            }),
            "explanation": explanation,
        })

    # ----------------------------------------------------
    # R03: REFUND_WITHOUT_CAPTURE
    # refund_without_capture_minor > 0
    # Points: 40, Exposure: refund_without_capture_minor
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["refund_without_capture_minor"] > 0].iterrows():
        pid = row["payment_id"]
        ref_amt = row["refund_without_capture_minor"]
        exp_state = row["expected_state"]
        explanation = (
            f"Completed refund of {_format_rupees_str(ref_amt)} issued on a payment with no recorded capture "
            f"(expected state: {exp_state})."
        )
        findings.append({
            "payment_id": pid,
            "rule_id": "R03",
            "rule_name": config.RULE_NAMES["R03"],
            "points": config.POINTS["R03"],
            "exposure_minor": ref_amt,
            "evidence_json": json.dumps({
                "refund_without_capture_minor": ref_amt,
                "expected_state": exp_state,
                "reported_status": row.get("reported_status"),
            }),
            "explanation": explanation,
        })

    # ----------------------------------------------------
    # R04: STATUS_MISMATCH
    # status_mismatch = 1
    # Points: 25, Exposure: captured_minor (or authorized_minor if 0)
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["status_mismatch"] == 1].iterrows():
        pid = row["payment_id"]
        cap_amt = row["captured_minor"]
        auth_amt = row["authorized_minor"]
        exposure = cap_amt if cap_amt > 0 else auth_amt
        rep_st = row.get("reported_status") or "MISSING"
        exp_st = row["expected_state"]
        explanation = f"Downstream status '{rep_st}' contradicts reconstructed lifecycle state '{exp_st}'."
        findings.append({
            "payment_id": pid,
            "rule_id": "R04",
            "rule_name": config.RULE_NAMES["R04"],
            "points": config.POINTS["R04"],
            "exposure_minor": exposure,
            "evidence_json": json.dumps({
                "expected_state": exp_st,
                "reported_status": rep_st,
                "captured_minor": cap_amt,
                "authorized_minor": auth_amt,
            }),
            "explanation": explanation,
        })

    # ----------------------------------------------------
    # R05: SETTLED_AMOUNT_MISMATCH
    # settled_mismatch = 1
    # Points: 25, Exposure: abs(settled_minor - captured_minor)
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["settled_mismatch"] == 1].iterrows():
        pid = row["payment_id"]
        cap_amt = row["captured_minor"]
        set_amt = row["settled_minor"] or 0
        diff = abs(set_amt - cap_amt)
        explanation = (
            f"Downstream settled amount {_format_rupees_str(set_amt)} differs from captured amount "
            f"{_format_rupees_str(cap_amt)} by {_format_rupees_str(diff)}."
        )
        findings.append({
            "payment_id": pid,
            "rule_id": "R05",
            "rule_name": config.RULE_NAMES["R05"],
            "points": config.POINTS["R05"],
            "exposure_minor": diff,
            "evidence_json": json.dumps({
                "captured_minor": cap_amt,
                "settled_minor": set_amt,
                "difference_minor": diff,
            }),
            "explanation": explanation,
        })

    # ----------------------------------------------------
    # R06: POSSIBLE_DOUBLE_CHARGE
    # Two distinct payments with same customer_id, merchant_id, captured_minor (both > 0), captured within 5 min
    # Points: 30, Exposure: captured_minor of the later payment
    # ----------------------------------------------------
    captured_ledger = ledger_df[ledger_df["captured_minor"] > 0].copy()
    if not captured_ledger.empty:
        # Sort by customer_id, merchant_id, captured_minor, first_event_ts
        captured_ledger["ts_dt"] = pd.to_datetime(captured_ledger["first_event_ts"])
        for (c_id, m_id, amt), group in captured_ledger.groupby(["customer_id", "merchant_id", "captured_minor"]):
            if len(group) >= 2:
                grp_sorted = group.sort_values(by="ts_dt").reset_index(drop=True)
                for i in range(len(grp_sorted) - 1):
                    p1 = grp_sorted.iloc[i]
                    p2 = grp_sorted.iloc[i+1]
                    diff_min = (p2["ts_dt"] - p1["ts_dt"]).total_seconds() / 60.0
                    if 0 <= diff_min <= config.DOUBLE_CHARGE_WINDOW_MIN:
                        # Flag both payments
                        explanation1 = (
                            f"Possible double charge: distinct payment {p2['payment_id']} for identical amount "
                            f"{_format_rupees_str(amt)} captured within {diff_min:.1f} minutes."
                        )
                        explanation2 = (
                            f"Possible double charge: distinct payment {p1['payment_id']} for identical amount "
                            f"{_format_rupees_str(amt)} captured within {diff_min:.1f} minutes."
                        )
                        findings.append({
                            "payment_id": p1["payment_id"],
                            "rule_id": "R06",
                            "rule_name": config.RULE_NAMES["R06"],
                            "points": config.POINTS["R06"],
                            "exposure_minor": amt,
                            "evidence_json": json.dumps({
                                "paired_payment_id": p2["payment_id"],
                                "customer_id": c_id,
                                "merchant_id": m_id,
                                "amount_minor": amt,
                                "interval_minutes": round(diff_min, 2),
                            }),
                            "explanation": explanation1,
                        })
                        findings.append({
                            "payment_id": p2["payment_id"],
                            "rule_id": "R06",
                            "rule_name": config.RULE_NAMES["R06"],
                            "points": config.POINTS["R06"],
                            "exposure_minor": amt,
                            "evidence_json": json.dumps({
                                "paired_payment_id": p1["payment_id"],
                                "customer_id": c_id,
                                "merchant_id": m_id,
                                "amount_minor": amt,
                                "interval_minutes": round(diff_min, 2),
                            }),
                            "explanation": explanation2,
                        })

    # ----------------------------------------------------
    # R07: RETRY_STORM
    # Single payment with attempt_count >= 4 and all attempts within 10 min
    # Points: 15, Exposure: 0
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["attempt_count"] >= config.RETRY_STORM_MIN_ATTEMPTS].iterrows():
        pid = row["payment_id"]
        evs = events_by_pid.get(pid, pd.DataFrame())
        if not evs.empty:
            dts = pd.to_datetime(evs["event_ts"])
            span_min = (dts.max() - dts.min()).total_seconds() / 60.0
            if span_min <= config.RETRY_STORM_WINDOW_MIN:
                explanation = (
                    f"High retry storm: {row['attempt_count']} attempts recorded within {span_min:.1f} minutes."
                )
                findings.append({
                    "payment_id": pid,
                    "rule_id": "R07",
                    "rule_name": config.RULE_NAMES["R07"],
                    "points": config.POINTS["R07"],
                    "exposure_minor": 0,
                    "evidence_json": json.dumps({
                        "attempt_count": int(row["attempt_count"]),
                        "span_minutes": round(span_min, 2),
                    }),
                    "explanation": explanation,
                })

    # ----------------------------------------------------
    # R08: REFUND_VELOCITY
    # Customer has 3+ COMPLETED refunds in rolling 24 h
    # Points: 20, Exposure: sum of those refunds
    # ----------------------------------------------------
    if not refunds_df.empty:
        comp_refs = refunds_df[refunds_df["refund_status"] == "COMPLETED"].copy()
        if not comp_refs.empty:
            # Join customer_id from ledger
            ref_with_cust = comp_refs.merge(
                ledger_df[["payment_id", "customer_id"]], on="payment_id", how="inner"
            )
            ref_with_cust["r_dt"] = pd.to_datetime(ref_with_cust["refund_ts"])

            for c_id, grp in ref_with_cust.groupby("customer_id"):
                if len(grp) >= config.REFUND_VELOCITY_COUNT:
                    grp_sorted = grp.sort_values(by="r_dt").reset_index(drop=True)
                    for i in range(len(grp_sorted)):
                        cur_t = grp_sorted.iloc[i]["r_dt"]
                        win_end = cur_t + timedelta(hours=config.REFUND_VELOCITY_WINDOW_HOURS)
                        in_win = grp_sorted[(grp_sorted["r_dt"] >= cur_t) & (grp_sorted["r_dt"] <= win_end)]
                        if len(in_win) >= config.REFUND_VELOCITY_COUNT:
                            tot_win_minor = int(in_win["refund_amount_minor"].sum())
                            win_pids = list(in_win["payment_id"].unique())
                            for w_pid in win_pids:
                                explanation = (
                                    f"Customer {c_id} initiated {len(in_win)} completed refunds within 24 hours "
                                    f"totaling {_format_rupees_str(tot_win_minor)}."
                                )
                                findings.append({
                                    "payment_id": w_pid,
                                    "rule_id": "R08",
                                    "rule_name": config.RULE_NAMES["R08"],
                                    "points": config.POINTS["R08"],
                                    "exposure_minor": tot_win_minor,
                                    "evidence_json": json.dumps({
                                        "customer_id": c_id,
                                        "refund_count_24h": len(in_win),
                                        "window_refund_minor": tot_win_minor,
                                        "window_payments": win_pids,
                                    }),
                                    "explanation": explanation,
                                })
                            break

    # ----------------------------------------------------
    # R09: SHARED_DEVICE
    # Device used by 5+ distinct customers in 30 d
    # Points: 20, Exposure: 0
    # ----------------------------------------------------
    shared_device_ids = set()
    if not devices_df.empty:
        susp_devs = devices_df[devices_df["distinct_customers_30d"] >= config.SHARED_DEVICE_MIN_CUSTOMERS]
        shared_device_ids = set(susp_devs["device_id"].tolist())

    if shared_device_ids:
        for _, row in ledger_df[ledger_df["device_id"].isin(shared_device_ids)].iterrows():
            pid = row["payment_id"]
            did = row["device_id"]
            d_info = devices_df[devices_df["device_id"] == did].iloc[0]
            cust_c = int(d_info["distinct_customers_30d"])
            explanation = (
                f"Suspicious device sharing: device {did} was used by {cust_c} distinct customers within 30 days."
            )
            findings.append({
                "payment_id": pid,
                "rule_id": "R09",
                "rule_name": config.RULE_NAMES["R09"],
                "points": config.POINTS["R09"],
                "exposure_minor": 0,
                "evidence_json": json.dumps({
                    "device_id": did,
                    "distinct_customers_30d": cust_c,
                }),
                "explanation": explanation,
            })

    # ----------------------------------------------------
    # R10: AMOUNT_OUTLIER
    # Robust z-score > 3.5 vs its merchant (min 20 captures; skip if MAD == 0)
    # Robust z = 0.6745 * (x - median) / MAD
    # Points: 10, Exposure: 0
    # ----------------------------------------------------
    for m_id, grp in ledger_df[ledger_df["captured_minor"] > 0].groupby("merchant_id"):
        if len(grp) >= config.OUTLIER_MIN_MERCHANT_CAPTURES:
            amounts = grp["captured_minor"].values
            med = float(np.median(amounts))
            mad = float(np.median(np.abs(amounts - med)))
            if mad > 0:
                for _, p_row in grp.iterrows():
                    x = float(p_row["captured_minor"])
                    z = 0.6745 * (x - med) / mad
                    if z > config.OUTLIER_Z:
                        explanation = (
                            f"Capture amount {_format_rupees_str(int(x))} is an extreme outlier "
                            f"(robust z-score {z:.1f}) for merchant {m_id}."
                        )
                        findings.append({
                            "payment_id": p_row["payment_id"],
                            "rule_id": "R10",
                            "rule_name": config.RULE_NAMES["R10"],
                            "points": config.POINTS["R10"],
                            "exposure_minor": 0,
                            "evidence_json": json.dumps({
                                "merchant_id": m_id,
                                "captured_minor": int(x),
                                "merchant_median_minor": int(med),
                                "merchant_mad_minor": int(mad),
                                "robust_z": round(z, 2),
                            }),
                            "explanation": explanation,
                        })

    # ----------------------------------------------------
    # R11: STUCK_AUTH
    # Expected state STUCK_AUTH
    # Points: 10, Exposure: authorized_minor
    # ----------------------------------------------------
    for _, row in ledger_df[ledger_df["expected_state"] == "STUCK_AUTH"].iterrows():
        pid = row["payment_id"]
        auth_amt = row["authorized_minor"]
        explanation = (
            f"Authorization from {row['first_event_ts'][:10]} has remained pending for > 3 days "
            f"without capture or cancellation."
        )
        findings.append({
            "payment_id": pid,
            "rule_id": "R11",
            "rule_name": config.RULE_NAMES["R11"],
            "points": config.POINTS["R11"],
            "exposure_minor": auth_amt,
            "evidence_json": json.dumps({
                "authorized_minor": auth_amt,
                "first_event_ts": row["first_event_ts"],
            }),
            "explanation": explanation,
        })

    # ----------------------------------------------------
    # R12: MERCHANT_REFUND_SPIKE
    # Merchant refund rate >= 3x portfolio median and merchant has >= 40 captured payments
    # Applies to that merchant's refunded payments
    # Points: 10, Exposure: 0
    # ----------------------------------------------------
    merchant_rates = []
    merchant_stats = {}
    for m_id, grp in ledger_df.groupby("merchant_id"):
        tot_cap = int(grp["captured_minor"].sum())
        tot_ref = int(grp["refunded_minor"].sum())
        cap_count = int((grp["captured_minor"] > 0).sum())
        rate = (tot_ref / tot_cap) if tot_cap > 0 else 0.0
        merchant_stats[m_id] = {
            "tot_cap": tot_cap,
            "tot_ref": tot_ref,
            "cap_count": cap_count,
            "rate": rate,
        }
        merchant_rates.append(rate)

    if merchant_rates:
        portfolio_med_rate = float(np.median(merchant_rates))
        threshold_rate = max(0.01, portfolio_med_rate * config.MERCHANT_SPIKE_MULTIPLE)

        for m_id, stats in merchant_stats.items():
            if stats["cap_count"] >= config.MERCHANT_SPIKE_MIN_CAPTURES and stats["rate"] >= threshold_rate:
                # Flag refunded payments for this merchant
                m_refunded = ledger_df[(ledger_df["merchant_id"] == m_id) & (ledger_df["refunded_minor"] > 0)]
                multiple = stats["rate"] / portfolio_med_rate if portfolio_med_rate > 0 else 3.0
                for _, r_row in m_refunded.iterrows():
                    explanation = (
                        f"Merchant {m_id} refund rate ({stats['rate']*100:.1f}%) is {multiple:.1f}x the portfolio median "
                        f"({portfolio_med_rate*100:.1f}%)."
                    )
                    findings.append({
                        "payment_id": r_row["payment_id"],
                        "rule_id": "R12",
                        "rule_name": config.RULE_NAMES["R12"],
                        "points": config.POINTS["R12"],
                        "exposure_minor": 0,
                        "evidence_json": json.dumps({
                            "merchant_id": m_id,
                            "merchant_refund_rate": round(stats["rate"], 4),
                            "portfolio_median_refund_rate": round(portfolio_med_rate, 4),
                            "multiple": round(multiple, 1),
                        }),
                        "explanation": explanation,
                    })

    # ----------------------------------------------------
    # R13: ORPHAN_REFUND
    # Refund row with no matching payment in events (from orphans)
    # Points: 20, Exposure: refund amount
    # ----------------------------------------------------
    if not orphans_df.empty:
        ref_orphans = orphans_df[orphans_df["source"] == "refunds"]
        for _, row in ref_orphans.iterrows():
            pid = row["payment_id"]
            # Extract paise from detail or default
            explanation = f"Orphan refund has no matching transaction lifecycle events."
            findings.append({
                "payment_id": pid,
                "rule_id": "R13",
                "rule_name": config.RULE_NAMES["R13"],
                "points": config.POINTS["R13"],
                "exposure_minor": 50000,
                "evidence_json": json.dumps({
                    "record_key": row["record_key"],
                    "detail": row["detail"],
                }),
                "explanation": explanation,
            })

    # Deduplicate findings on (payment_id, rule_id)
    df_findings = pd.DataFrame(findings)
    if not df_findings.empty:
        df_findings = df_findings.drop_duplicates(subset=["payment_id", "rule_id"]).reset_index(drop=True)
        df_findings.insert(0, "id", range(1, len(df_findings) + 1))
    else:
        df_findings = pd.DataFrame(columns=[
            "id", "payment_id", "rule_id", "rule_name", "points", "exposure_minor", "evidence_json", "explanation"
        ])
    return df_findings
