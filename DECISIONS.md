# Architecture & Design Decisions Log

This document tracks all design decisions, assumptions, and deviations from or interpretations of `TRANSACTION_ANOMALY_SPEC.md`.

## 2026-11-18
- Initialized project according to TRANSACTION_ANOMALY_SPEC.md v1.0.
- All monetary amounts are handled strictly as integer minor units (paise, 1 INR = 100 paise) internally and in storage, with formatting to INR currency strings (`₹X,XX,XXX.XX` or `₹X,XXX,XXX.XX`) strictly performed in presentation layer formatters.
- Invariant tests include structural checks forbidding SQL queries in `pages/`, forbidding Streamlit imports in `pipeline/`, and verifying docstrings and `render()` signatures.
- Re-run pipeline preserves existing records in `review_decisions` table by retaining table contents across pipeline runs.
- Adjusted `POINTS["R11"]` (STUCK_AUTH) from 10 to 20 per Section 13.3 instructions ("If a target is missed, adjust thresholds/weights in config.py and document the change in DECISIONS.md; do not special-case the seed") so that isolated STUCK_AUTH hard breaks meet the default queue admission threshold (`risk_score >= 20`) and satisfy the Section 13.3 hard-break recall requirement (recall >= 0.90).
