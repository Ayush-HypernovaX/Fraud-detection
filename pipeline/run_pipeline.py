"""
Pipeline orchestrator executing data generation, cleaning, reconciliation, rules, scoring, and storage.

Reads: CLI arguments or function parameters (seed, db_path).
Returns: Execution statistics dictionary.
"""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
from typing import Dict, Any, Optional
import uuid

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from pipeline.generate_data import generate_all_data
from pipeline.clean import clean_all
from pipeline.reconcile import reconcile_ledger
from pipeline.rules import evaluate_rules
from pipeline.store import load_pipeline_data
from pipeline.measures import compute_summary_measures


def run_pipeline(seed: int = config.SEED_DEFAULT, db_path: Optional[Any] = None) -> Dict[str, Any]:
    """
    Execute end-to-end data pipeline from raw generation to SQLite persistence.
    
    Reads: seed and configuration.
    Returns: Execution statistics dictionary.
    """
    t_start = time.time()
    started_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    run_id = f"RUN_{uuid.uuid4().hex[:12].upper()}"

    # 1. Generate synthetic raw data
    gen_counts = generate_all_data(seed=seed, output_dir=config.RAW_DIR)

    # 2. Clean and standardize raw files
    clean_res = clean_all(raw_dir=config.RAW_DIR)

    # 3. Lifecycle reconciliation
    ledger_df = reconcile_ledger(
        events_df=clean_res["stg_events"],
        refunds_df=clean_res["stg_refunds"],
        status_df=clean_res["stg_status"],
    )

    # 4. Anomaly rules evaluation
    findings_df = evaluate_rules(
        ledger_df=ledger_df,
        events_df=clean_res["stg_events"],
        refunds_df=clean_res["stg_refunds"],
        devices_df=clean_res["dim_devices"],
        orphans_df=clean_res["orphans"],
    )

    finished_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # 5. Package for storage
    storage_payload = {
        "dim_customers": clean_res["dim_customers"],
        "dim_merchants": clean_res["dim_merchants"],
        "dim_devices": clean_res["dim_devices"],
        "stg_events": clean_res["stg_events"],
        "events_dropped": clean_res["events_dropped"],
        "stg_refunds": clean_res["stg_refunds"],
        "stg_status": clean_res["stg_status"],
        "orphans": clean_res["orphans"],
        "dq_log": clean_res["dq_log"],
        "ledger": ledger_df,
        "findings": findings_df,
        "pipeline_run": {
            "run_id": run_id,
            "seed": seed,
            "started_at": started_at,
            "finished_at": finished_at,
            "raw_rows": {k: v for k, v in clean_res["row_conservation"].items()},
            "kept_rows": {
                "events": len(clean_res["stg_events"]),
                "refunds": len(clean_res["stg_refunds"]),
                "status": len(clean_res["stg_status"]),
                "ledger": len(ledger_df),
                "findings": len(findings_df),
            },
        },
    }

    # 6. Load into database (strictly preserves review_decisions)
    load_pipeline_data(storage_payload, db_path=db_path)

    elapsed_sec = round(time.time() - t_start, 2)
    measures = compute_summary_measures(db_path=db_path)

    summary = {
        "run_id": run_id,
        "seed": seed,
        "elapsed_seconds": elapsed_sec,
        "payments": len(ledger_df),
        "events_cleaned": len(clean_res["stg_events"]),
        "findings": len(findings_df),
        "queue_size": measures.get("M7_queue_size", 0),
        "money_at_risk_rupees": measures.get("M2_money_at_risk_rupees", 0.0),
        "break_rate": measures.get("M1_break_rate", 0.0),
    }
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run transaction anomaly detection pipeline.")
    parser.add_argument("--seed", type=int, default=config.SEED_DEFAULT, help="Random seed")
    args = parser.parse_args()

    print(f"Starting pipeline with seed {args.seed}...")
    res = run_pipeline(seed=args.seed)
    print("\n--- Pipeline Execution Summary ---")
    print(f"Run ID:            {res['run_id']}")
    print(f"Seed:              {res['seed']}")
    print(f"Elapsed Time:      {res['elapsed_seconds']} s")
    print(f"Payments Processed: {res['payments']:,}")
    print(f"Events Ingested:   {res['events_cleaned']:,}")
    print(f"Findings Raised:   {res['findings']:,}")
    print(f"Review Queue Size: {res['queue_size']:,}")
    print(f"Money at Risk:     ₹{res['money_at_risk_rupees']:,.2f}")
    print(f"Break Rate:        {res['break_rate']*100:.2f}%\n")
