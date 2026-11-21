"""
Risk scoring, severity assignment, non-overlapping exposure calculation, and queue ranking.

Reads: Findings and ledger DataFrames.
Returns: Scored and prioritized review queue DataFrame.
"""

import pandas as pd
import config


def get_severity_band(score: int) -> str:
    """Return the severity classification band based on risk score cutoffs."""
    for band, cutoff in config.SEVERITY_BANDS:
        if score >= cutoff:
            return band
    return "ROUTINE"


def compute_scores(findings_df: pd.DataFrame, ledger_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate fired rules per payment, cap risk score at 100, calculate non-overlapping exposure (MAX),
    assign severity bands, and sort by priority (score desc, exposure desc, payment_id asc).
    
    Reads: findings_df, ledger_df.
    Returns: Scored review queue DataFrame.
    """
    if findings_df.empty or ledger_df.empty:
        return pd.DataFrame(columns=[
            "rank", "payment_id", "customer_id", "merchant_id", "device_id",
            "captured_minor", "refunded_minor", "net_minor", "expected_state", "reported_status",
            "risk_score", "severity", "rules_fired", "rule_names", "exposure_minor"
        ])

    # Aggregate findings per payment
    # Score = min(100, sum of distinct rule points)
    # Exposure = MAX(exposure_minor across fired rules) per payment to prevent double counting
    agg_rows = []
    for pid, group in findings_df.groupby("payment_id"):
        distinct_rules = group.drop_duplicates(subset=["rule_id"])
        total_points = distinct_rules["points"].sum()
        risk_score = min(100, int(total_points))
        rules_fired = len(distinct_rules)
        rule_names_str = ",".join(distinct_rules["rule_name"].tolist())
        exposure_minor = int(group["exposure_minor"].max())

        agg_rows.append({
            "payment_id": pid,
            "risk_score": risk_score,
            "rules_fired": rules_fired,
            "rule_names": rule_names_str,
            "exposure_minor": exposure_minor,
        })

    agg_df = pd.DataFrame(agg_rows)

    # Join with ledger
    merged = agg_df.merge(
        ledger_df[[
            "payment_id", "customer_id", "merchant_id", "device_id",
            "captured_minor", "refunded_minor", "net_minor", "expected_state", "reported_status"
        ]],
        on="payment_id",
        how="inner"
    )

    if merged.empty:
        return pd.DataFrame()

    # Assign severity
    merged["severity"] = merged["risk_score"].apply(get_severity_band)

    # Sort priority: risk_score DESC, exposure_minor DESC, payment_id ASC
    sorted_df = merged.sort_values(
        by=["risk_score", "exposure_minor", "payment_id"],
        ascending=[False, False, True]
    ).reset_index(drop=True)

    sorted_df.insert(0, "rank", range(1, len(sorted_df) + 1))
    return sorted_df
