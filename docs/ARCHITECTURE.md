# System Architecture & Data Flow

This document details the architectural design, end-to-end data flow, module boundaries, and dependency layering of the **Transaction Anomaly & Refund Investigation System**.

---

## 1. End-to-End Data Flow

```mermaid
flowchart TD
    subgraph Ingestion ["1. Data Ingestion & Cleaning"]
        Raw["Raw CSV Files\n(transactions, customers, merchants,\nrefunds, payment_status, device_summary)"] --> Clean["pipeline.clean\n• Normalisation\n• L1/L2 Deduplication\n• Orphan Identification\n• Row Conservation Logging"]
        Clean --> DQLog[("dq_log & orphans")]
        Clean --> Staging[("Staging Tables\nstg_events, stg_refunds,\nstg_status, dim_*")]
    end

    subgraph Reconciliation ["2. Lifecycle Reconciliation"]
        Staging --> Reconcile["pipeline.reconcile\n• Event Ordering & Attempt Aggregation\n• First Capture vs Extra Capture\n• Expected State Machine\n• Status & Amount Mismatch Checks\n• Cross-Payment Matching"]
        Reconcile --> Ledger[("ledger Table\n(Exactly 1 row per payment)")]
    end

    subgraph RulesAndScoring ["3. Anomaly Rules & Scoring"]
        Ledger --> Rules["pipeline.rules\n• Evaluate Rules R01 - R13\n• Points & Financial Exposure\n• Human-Readable Explanations"]
        Staging --> Rules
        Rules --> Findings[("findings Table\n(Granular rule violations)")]
        Findings --> Scoring["pipeline.score\n• Risk Score Capping (0-100)\n• Non-Overlapping Exposure\n• Severity Banding & Ranking"]
        Scoring --> ReviewQueue[("review_queue View & Store")]
    end

    subgraph Storage ["4. SQLite Persistence"]
        DB[("payments.db\nSQLite with WAL Mode & B-Tree Indexes")]
        Ledger -.-> DB
        Findings -.-> DB
        Staging -.-> DB
        DQLog -.-> DB
    end

    subgraph UI ["5. Presentation & Investigation (Streamlit)"]
        DB --> StoreAPI["pipeline.store (Query Helpers)"]
        StoreAPI --> Measures["pipeline.measures (M1-M8)"]
        StoreAPI --> Pages["Streamlit UI Pages\n• Overview\n• Merchants & Devices\n• Review Queue\n• Case Detail\n• Ledger\n• Data Quality\n• Audit Report"]
        Pages --> ReviewDecisions[("review_decisions Table\n(Append-only Investigator Audit Trail)")]
    end
```

---

## 2. Module Responsibilities

| Module | Location | Primary Responsibility | Reads | Emits |
|---|---|---|---|---|
| `config.py` | Root | Central configuration, thresholds, weights, paths, and color palettes | None | Constants, dictionaries, paths |
| `pipeline.generate_data` | `pipeline/` | Reproducible synthetic data generation with injected edge cases and noise | Seed, volumes | Raw CSV files, `anomaly_truth.csv` |
| `pipeline.clean` | `pipeline/` | Standardisation, type parsing, L1/L2 deduplication, and row conservation logging | Raw CSV files | Staging DataFrames, `dq_log`, `orphans` |
| `pipeline.reconcile` | `pipeline/` | Reconciling payment lifecycles into a single authoritative ledger row | Staging events, refunds, status | Single-row-per-payment `ledger` DataFrame |
| `pipeline.rules` | `pipeline/` | Evaluating explainable anomaly detection rules (R01–R13) | Ledger, staging events, devices | `findings` DataFrame with human explanations |
| `pipeline.score` | `pipeline/` | Scoring, severity assignment, non-overlapping exposure calculation, and ranking | Findings, ledger | Prioritized review queue view dataset |
| `pipeline.measures` | `pipeline/` | Calculating summary measures M1–M8 and generating analytical narrative | Database / DataFrames | Summary metrics dictionary, interpretation text |
| `pipeline.store` | `pipeline/` | SQLite schema management, data persistence, parameterised queries, and invariant checks | Pipeline DataFrames, SQL queries | SQLite tables, views, query helper DataFrames |
| `pipeline.report` | `pipeline/` | Standalone audit report generation | Store / measures | Markdown & HTML audit reports |
| `pipeline.run_pipeline` | `pipeline/` | Orchestration CLI and callable entry point | Seed, config | Complete pipeline run statistics |
| `ui.state` | `ui/` | Managing Streamlit session state and shared selection pointers | Session state | State accessors / mutators |
| `ui.filters` | `ui/` | Global sidebar filtering and pipeline re-run trigger | User sidebar inputs | Session state filter dictionary |
| `ui.components` | `ui/` | Reusable presentation widgets (KPIs, badges, empty states, formatters) | Formatter inputs | HTML and Streamlit UI components |
| `ui.charts` | `ui/` | All Plotly chart construction | DataFrames | Configured Plotly Figure objects |
| `ui.styles` | `ui/` | CSS snippets and theme color mappings | `config.py` | Injected stylesheet string |
| `pages.*` | `pages/` | Individual UI views exposing a single `render()` function | UI components, charts, store helpers | Interactive Streamlit page views |
| `app.py` | Root | Main application navigation registry and shell | Page definitions, sidebar | Streamlit application execution |

---

## 3. Strict Layering Architecture

Dependencies flow strictly in one direction:

$$\text{config.py} \longrightarrow \text{pipeline/*} \longrightarrow \text{ui/*} \longrightarrow \text{pages/*} \longrightarrow \text{app.py}$$

- **No Streamlit in Pipeline:** Modules in `pipeline/` never import `streamlit`. They are pure Python / pandas / sqlite3.
- **No SQL in Pages:** Modules in `pages/` never construct raw SQL queries (`SELECT`, `INSERT`) or import `sqlite3`. All database interactions are mediated via `pipeline.store`.
- **Centralized Plotly Visuals:** All Plotly chart constructions reside strictly in `ui/charts.py`.
- **Zero Magic Numbers:** All operational thresholds, scoring weights, and severity cutoffs are defined exclusively in `config.py`.
- **Money Representation Rule:** All monetary calculations, ledger columns, and storage schemas use **integer minor units (paise)**. Floats are prohibited in the financial transaction path.
