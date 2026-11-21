<div align="center">

# 🛡️ SentinelPay · Transaction Anomaly & Refund Investigation Platform

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://share.streamlit.io/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.14-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/pytest-29%20passed-success.svg)](tests/)
[![Architecture](https://img.shields.io/badge/storage-SQLite%20WAL%20Mode-orange.svg)](docs/ARCHITECTURE.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

*An enterprise-grade, explainable transaction monitoring and dispute investigation platform for digital payment systems. Ingests raw telemetry, performs 3-tier idempotent deduplication, reconciles payment lifecycles into an authoritative ledger, detects complex anomalies with deterministic rule evidence, and delivers an interactive triage dashboard for risk analysts.*

[**🚀 Explore Live Demo**](https://share.streamlit.io/) · [**📖 Architecture Guide**](docs/ARCHITECTURE.md) · [**📋 Rule Catalogue**](docs/RULES.md) · [**📊 Data Dictionary**](docs/DATA_DICTIONARY.md)

</div>

---

## 🌟 Executive Overview

In digital payment platforms, reconciliation failures, double debits, and refund fraud cost fintechs millions annually in merchant write-offs, chargeback fines, and operational overhead. 

**SentinelPay** addresses this by providing end-to-end data integrity and explainable risk scoring:
- **Zero-Loss Data Ingestion:** 3-tier cleaning pipeline enforcing raw row conservation: `Raw = Kept + L1 Exact Dupes + L2 Idempotent Dupes + Rejected + Orphans`.
- **Authoritative Reconciliation:** 1 row per payment lifecycle reconciling multi-attempt `AUTH`, `CAPTURE`, `VOID`, `FAIL`, and partial or full `REFUND` events against downstream processor settlement statements.
- **Explainable Anomaly Detection (R01–R13):** 13 deterministic, auditable rules generating point-based risk scores (0–100) with mathematical evidence JSON and human-readable natural language justifications.
- **Auditable Triage Operations:** Full investigator queue with single and bulk decision workflows persisted in an append-only SQLite audit log.

---

## 📊 Interactive Dashboard Walkthrough

The platform features 7 dedicated pages across 3 operational domains:

```
Monitor (Executive Insights)
  ├── 📊 Overview            → Executive KPIs, daily volume/refund trends, lifecycle distribution, temporal heatmaps
  └── 🏪 Merchants & Devices → Merchant risk profiles, refund spike trajectories, and shared hardware fraud clusters

Investigate (Analyst Operations)
  ├── 🔍 Review Queue        → Priority-sorted queue, severity bands, multi-attribute slicing, bulk decisioning
  ├── 📁 Case Detail         → Interactive event timeline, fired rule evidence cards, entity history, decision form
  └── 📑 Reconciled Ledger   → Authoritative 1-row-per-payment ledger, quick break toggles, drilldown lifecycle drawer

Governance (Audit & Compliance)
  ├── 🧹 Data Quality        → Row conservation waterfall, dq_log audit trail, orphan inspector, 10 runtime invariants
  └── 📋 Audit Report        → Dynamic compliance report generated from database truth; exportable as Markdown and HTML
```

---

## 🏗️ System Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Ingestion ["1. Multi-Source Ingestion & 3-Tier Deduplication"]
        R1[Raw Gateway Events] --> C[clean.py]
        R2[Acquirer Refunds] --> C
        R3[Downstream Status] --> C
        C --> |L1: Exact Duplicates| DQ[dq_log]
        C --> |L2: Idempotent Retries| DQ
        C --> |L3: Missing References| ORPH[orphans]
        C --> CleanEvents[Cleaned Telemetry Data]
    end

    subgraph Reconciliation ["2. State Machine Reconciliation"]
        CleanEvents --> REC[reconcile.py]
        REC --> |Reconstructed State vs Processor Status| LEDGER[(reconciled ledger)]
    end

    subgraph Detection ["3. Anomaly Rules & Scoring"]
        LEDGER --> RULES[rules.py: R01 - R13]
        RULES --> FINDINGS[(findings table)]
        FINDINGS --> SCORE[score.py]
        SCORE --> QUEUE[(review_queue view)]
    end

    subgraph Presentation ["4. Streamlit Interactive Application"]
        QUEUE --> UI[app.py / pages/]
        LEDGER --> UI
        FINDINGS --> UI
        UI --> |Analyst Determinations| DEC[(review_decisions)]
    end
```

---

## ⚡ 13 Anomaly Detection Rules (R01–R13)

SentinelPay detects operational anomalies across four key categories with granular point assignments:

| Rule ID | Anomaly Name | Condition / Detection Logic | Points | Financial Exposure |
|---|---|---|---|---|
| **R01** | `DUPLICATE_CAPTURE` | Payment captured $\ge 2$ times after L1/L2 deduplication | 40 | Sum of excess captured amounts |
| **R02** | `OVER_REFUND` | Cumulative completed refunds exceed captured amount | 45 | Over-refunded delta (`refunded - captured`) |
| **R03** | `REFUND_WITHOUT_CAPTURE` | Refund completed on an uncaptured or failed payment | 40 | Total completed refund amount |
| **R04** | `STATUS_MISMATCH` | Processor status contradicts reconstructed lifecycle state | 25 | Total captured amount |
| **R05** | `SETTLED_AMOUNT_MISMATCH` | Processor settled amount differs from capture by > ₹1 | 25 | Absolute settlement delta |
| **R06** | `POSSIBLE_DOUBLE_CHARGE` | Same customer, merchant, and amount captured within 5 min | 30 | Secondary duplicate capture value |
| **R07** | `RETRY_STORM` | $\ge 4$ authorization attempts within 10 minutes | 15 | Captured amount |
| **R08** | `REFUND_VELOCITY` | Customer initiates $\ge 3$ refunds within rolling 24 hours | 20 | Total 24h refund sum |
| **R09** | `SHARED_DEVICE` | Hardware device fingerprint linked to $\ge 5$ distinct customer IDs | 20 | Total payments on device |
| **R10** | `AMOUNT_OUTLIER` | Robust $z$-score > 3.5 relative to merchant's ticket distribution | 10 | Transaction value |
| **R11** | `STUCK_AUTH` | Authorization pending $> 3$ days without capture, void, or failure | 20 | Authorized amount |
| **R12** | `MERCHANT_REFUND_SPIKE` | Merchant daily refund rate $\ge 3\times$ portfolio median ($\ge 40$ txns) | 10 | Merchant daily refund value |
| **R13** | `ORPHAN_REFUND` | Refund reference to a payment ID absent from event logs | 20 | Orphan refund amount |

---

## 📈 Summary Measures (M1–M8)

The engine computes key portfolio health metrics dynamically:
- **M1 (Reconciliation Break Rate):** Percentage of ledger records exhibiting state or settlement contradictions (Target: $< 10\%$).
- **M2 (Money at Risk):** Total non-overlapping financial exposure across active queue findings.
- **M3 (Retry Recovery Rate):** Proportion of initially failed authorizations recovered on subsequent attempts.
- **M4 (Net Settlement):** Gross captured transaction value minus completed customer refunds.
- **M5 (Data Quality Loss Ratio):** Dropped/duplicate rows divided by total raw ingested rows.
- **M6 (Average Time to Break Resolution):** Duration between authorization and reconciliation error detection.
- **M7 (Review Queue Depth):** Count and severity breakdown of cases scoring $\ge 20$.
- **M8 (Analyst Review Throughput):** Percentage of flagged anomalies evaluated and resolved.

---

## 🚀 Quickstart & Setup

### Option A: 1-Click Cloud Deployment (Streamlit Community Cloud)

1. Fork or push this repository to your GitHub account.
2. Visit [**share.streamlit.io**](https://share.streamlit.io/) and click **New app**.
3. Select your repository:
   - **Repository:** `YourUsername/fraud-detection` (or `transaction-anomaly-monitor`)
   - **Branch:** `main`
   - **Main file path:** `app.py`
4. Click **Deploy!**
   > *Note: On initial launch, the application automatically self-seeds the sample database with 5,000 transactions and 1,300+ findings in ~12 seconds.*

---

### Option B: Local Installation

#### 1. Clone the repository
```bash
git clone https://github.com/Ayush-HypernovaX/fraud-detection.git
cd fraud-detection
```

#### 2. Create and activate a virtual environment
```bash
python -m venv .venv

# Windows:
.venv\Scripts\activate

# macOS / Linux:
source .venv/bin/activate
```

#### 3. Install dependencies
```bash
pip install -r requirements.txt
```

#### 4. Run the data pipeline (Seed 42)
```bash
python pipeline/run_pipeline.py --seed 42
```
*Output Summary:*
```text
--- Pipeline Execution Summary ---
Run ID:             RUN_6896460ED397
Payments Processed: 5,000
Events Ingested:    10,291
Findings Raised:    1,308
Review Queue Size:  867
Money at Risk:      ₹1,323,620.64
Recon Break Rate:   9.36%
```

#### 5. Launch the Streamlit application
```bash
streamlit run app.py
```
Open [**http://localhost:8501**](http://localhost:8501) in your browser.

---

## 🧪 Comprehensive Verification Suite

Run all 29 automated tests covering 3-tier deduplication, state reconciliation, financial integrity, scoring caps, and all 10 runtime invariants:

```bash
pytest -v
```

```text
tests/test_clean.py ......                               [ 17%]
tests/test_end_to_end.py .                               [ 20%]
tests/test_invariants.py ......                          [ 41%]
tests/test_reconcile.py ......                           [ 62%]
tests/test_rules.py ....                                 [ 75%]
tests/test_score.py ....                                 [ 89%]
tests/test_store.py ...                                  [100%]

============================= 29 passed in 14.50s =============================
```

### System Integrity Invariants Verified
1. **Inv 01:** Raw row conservation ($N_{\text{raw}} = N_{\text{kept}} + N_{\text{dupes}} + N_{\text{rejected}} + N_{\text{orphans}}$).
2. **Inv 02:** Unique payment IDs ($N_{\text{ledger}} = N_{\text{distinct payments}}$).
3. **Inv 03:** Capture sequence validity ($N_{\text{captures}} = 0$ on un-authorized payments).
4. **Inv 04:** Risk score upper bound ($0 \le \text{Risk Score} \le 100$).
5. **Inv 05:** Severity cutoff monotonicity (`CRITICAL` $\ge 70$, `HIGH` $\ge 40$, `MEDIUM` $\ge 20$).
6. **Inv 06:** Financial minor unit integer integrity (paise representation; strictly zero float arithmetic in pipeline).
7. **Inv 07:** Non-overlapping financial exposure ($0 \le \text{Exposure} \le \text{Captured Amount}$).
8. **Inv 08:** Review queue indexing ($S_{\text{queue}} \iff \text{Risk Score} \ge 20$).
9. **Inv 09:** Decision persistence audit trail (append-only history with timestamp and reviewer ID).
10. **Inv 10:** Zero Streamlit dependencies in `pipeline/` and zero SQL queries in `pages/`.

---

## 🛠️ Utility Scripts

- **Export Decision History:**
  ```bash
  python scripts/export_decisions.py
  ```
  Exports all investigator triage actions to a timestamped backup CSV.

- **Reset Local Database:**
  ```bash
  python scripts/reset_db.py --force
  ```
  Purges the local SQLite database file for a clean development slate.

---

## 📁 Repository Layout

```text
├── app.py                     # Application entry point & multipage router
├── config.py                  # Single source of truth for constants & thresholds
├── DECISIONS.md               # Architecture decision log & calibration notes
├── requirements.txt           # Minimal pinned production dependencies
├── .streamlit/
│   └── config.toml            # Visual theme, typography & palette configuration
├── pipeline/                  # Pure computational engine (Zero Streamlit imports)
│   ├── generate_data.py       # Seed-deterministic transaction generator
│   ├── clean.py               # L1/L2/L3 deduplication & normalization
│   ├── reconcile.py           # 1-row-per-payment state machine reconciliation
│   ├── rules.py               # R01-R13 explainable anomaly rules
│   ├── score.py               # Risk scoring, severity bands & ranking
│   ├── measures.py            # Summary measures M1-M8 & narrative generator
│   ├── store.py               # SQLite schema, WAL mode & invariant checks
│   └── report.py              # Dynamic Markdown & standalone HTML report builder
├── ui/                        # Reusable presentation layer
│   ├── components.py          # KPI accent cards, severity badges & formatters
│   ├── charts.py              # Theme-unified Plotly visualization builders
│   ├── filters.py             # Global sidebar filter controls
│   ├── styles.py              # Custom CSS injections & layout rules
│   └── state.py               # Session state accessors & defaults
├── pages/                     # Dedicated views (single render() interface)
│   ├── overview.py            # Executive KPI & macro trend dashboard
│   ├── merchants_devices.py   # Counterparty portfolios & hardware clusters
│   ├── review_queue.py        # Prioritized investigator triage queue
│   ├── case_detail.py         # Single-payment deep forensic inspection
│   ├── ledger.py              # Reconciled payment lifecycle ledger
│   ├── data_quality.py        # Ingestion waterfall & invariant verifications
│   └── audit_report.py        # System compliance & governance report
├── docs/                      # Technical documentation
│   ├── ARCHITECTURE.md        # Deep-dive architecture & layer boundaries
│   ├── DATA_DICTIONARY.md     # Full schema documentation & column semantics
│   └── RULES.md               # Complete R01-R13 rules reference guide
└── tests/                     # 29 automated pytest verification tests
```

---

## 📜 License & Credits

Distributed under the MIT License. Built with ❤️ for financial technology risk, data integrity, and payments engineering teams.
