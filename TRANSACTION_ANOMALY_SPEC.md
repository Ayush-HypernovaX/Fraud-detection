# Transaction Anomaly & Refund Investigation: Full Build Specification

> **For Antigravity.** Build exactly what this document specifies. Read the whole file before writing code. Work through the phases in Section 15 in order. After each phase, run the checks listed for it and fix failures before moving on. Do not invent features, columns or rules that are not described here. If something is ambiguous, pick the simplest reading, record it in `DECISIONS.md`, and continue.

---

## 1. Goal

Build a monitoring application for a (synthetic) online payment service. It must:

1. Load six messy raw files (transactions, customers, merchants, refunds, payment status, device summary).
2. Clean them, removing duplicates and handling retries, and log every correction.
3. Reconcile each payment's lifecycle (authorize, capture, void/fail, refunds) into one ledger row.
4. Score unusual patterns with explainable rules and rank them into a manual review queue.
5. Present everything in a fully interactive dashboard where a reviewer can click any item, inspect the supporting records, and record a decision.
6. Generate an audit report.

**Deliverables (the "expected outcome"):**

| # | Deliverable | Where it lives |
|---|---|---|
| 1 | Transaction dashboard | UI page "Overview" |
| 2 | Reconciled payment ledger | SQLite table `ledger` and UI page "Ledger" |
| 3 | Explainable review queue | SQLite view `review_queue` and UI page "Review Queue" |
| 4 | Audit report | UI page "Audit Report" and downloadable `.md` / `.html` |
| 5 | At least three summary measures and a short interpretation | Overview page and Audit Report (Section 9) |

---

## 2. Tech Stack (fixed; do not substitute)

| Layer | Choice | Reason |
|---|---|---|
| Language | Python 3.11+ | Single language end to end |
| Data wrangling | pandas | Familiar, enough for this data size |
| Storage | SQLite (`data/processed/payments.db`) via `sqlite3` + pandas | Zero setup, queryable with SQL |
| UI | Streamlit (>= 1.40, multipage via `st.navigation`) | Fast to build, fully interactive |
| Charts | Plotly (`plotly.express` / `graph_objects`) | Hover, zoom, click interactions |
| Tests | pytest | Verification of logic |
| Dependencies | `requirements.txt` with pinned minimum versions | Reproducible |

`requirements.txt`:
```
pandas>=2.2
numpy>=1.26
streamlit>=1.40
plotly>=5.22
pytest>=8.0
```

**Money rule (critical):** All money is stored and computed as **integer minor units (paise)**, never floats. Raw files carry rupee amounts as decimal text; convert with `decimal.Decimal` then `int(amount * 100)`. Format to rupees only at display time (`₹1,23,456.78`, Indian digit grouping is optional; `₹1,234,567.89` is acceptable).

---

## 3. Project Structure and Organisation

Organisation rules come first because everything else depends on them. Follow them strictly so a new reader can find any file in seconds.

### 3.1 Folder layout (create exactly this; no extra top-level folders)

```
txn-anomaly-monitor/
│
├── README.md                     # purpose, setup, run steps, screenshots, limitations
├── DECISIONS.md                  # every assumption or deviation, dated, one bullet each
├── requirements.txt
├── .gitignore                    # data/raw, data/processed, __pycache__, .pytest_cache, .venv
├── .streamlit/
│   └── config.toml               # theme colours, wide layout, hide default menu items
├── app.py                        # ONLY entry point: page registry + navigation groups + global sidebar
├── config.py                     # ALL thresholds, weights, paths, colours, labels (no magic numbers elsewhere)
│
├── pipeline/                     # data logic. No Streamlit imports allowed in this package.
│   ├── __init__.py
│   ├── generate_data.py          # 1. synthetic generator (seeded)
│   ├── clean.py                  # 2. cleaning + dedupe + dq_log
│   ├── reconcile.py              # 3. lifecycle reconciliation -> ledger
│   ├── rules.py                  # 4. anomaly rules -> findings
│   ├── score.py                  # 5. scoring + ranking
│   ├── measures.py               # 6. summary measures M1-M8
│   ├── store.py                  # SQLite schema, loaders, query helpers, runtime invariant checks
│   ├── report.py                 # audit report builder (Markdown + HTML)
│   └── run_pipeline.py           # orchestrates steps 1-6 + load; CLI and callable
│
├── ui/                           # shared UI code. No pipeline logic here, only calls store/measures.
│   ├── __init__.py
│   ├── state.py                  # session_state keys, selected payment, filter object, helpers
│   ├── filters.py                # global sidebar filters + "Clear filters"
│   ├── components.py             # KPI card, severity badge, money/number formatters, empty-state, download button
│   ├── charts.py                 # every Plotly chart builder (one function per chart, returns a Figure)
│   └── styles.py                 # CSS snippet + colour map imported from config.py
│
├── pages/                        # one file per page; each exposes a single render() function
│   ├── overview.py
│   ├── merchants_devices.py
│   ├── review_queue.py
│   ├── case_detail.py
│   ├── ledger.py
│   ├── data_quality.py
│   └── audit_report.py
│
├── data/
│   ├── raw/                      # generated messy CSVs (git-ignored)
│   └── processed/                # payments.db (git-ignored)
│
├── docs/
│   ├── ARCHITECTURE.md           # data flow diagram (text/mermaid) + module responsibilities
│   ├── DATA_DICTIONARY.md        # every table and column, type, meaning, units
│   └── RULES.md                  # rule catalogue R01-R13: condition, points, exposure, example
│
├── scripts/
│   ├── reset_db.py               # drops processed DB (asks for confirmation; keeps nothing)
│   └── export_decisions.py       # dumps review_decisions to CSV for backup
│
└── tests/
    ├── conftest.py               # shared tiny fixture DataFrames and temp DB builder
    ├── fixtures/                 # small hand-built CSVs used by unit tests
    ├── test_clean.py
    ├── test_reconcile.py
    ├── test_rules.py
    ├── test_score.py
    ├── test_store.py
    ├── test_invariants.py
    └── test_end_to_end.py
```

Run commands (put in README):
```
pip install -r requirements.txt
python -m pipeline.run_pipeline --seed 42
streamlit run app.py
pytest -q
```

### 3.2 Layering (dependencies point one way only)

```
config.py  <-  pipeline/*  <-  ui/*  <-  pages/*  <-  app.py
```
- `pipeline/` never imports from `ui/` or `pages/`, and never imports Streamlit.
- `pages/` never contain SQL or pandas business logic. They call `store.py` / `measures.py` for data and `ui/charts.py` / `ui/components.py` for visuals.
- All SQL lives only in `store.py`. All Plotly figure construction lives only in `ui/charts.py`.
- All thresholds, weights, labels, colours and paths live only in `config.py`.

### 3.3 Naming and code conventions
- Files and functions: `snake_case`. Constants: `UPPER_SNAKE`. Classes (if any): `PascalCase`.
- Money columns end in `_minor` (integer paise). Timestamp columns end in `_ts`. Boolean-like flags are 0/1 integers.
- Every module starts with a docstring (what it does, what it reads, what it returns).
- Every public function has type hints and a one-line docstring.
- Page files expose exactly one entry point `render()`; chart builders are named `fig_<what>()`; query helpers are named `get_<what>()`.
- One responsibility per file; if a file passes about 300 lines, split it.

### 3.4 Navigation (grouped; defined once in `app.py` with `st.navigation`)

| Group | Page (title in sidebar) | File |
|---|---|---|
| **Monitor** | Overview | `pages/overview.py` |
| **Monitor** | Merchants & Devices | `pages/merchants_devices.py` |
| **Investigate** | Review Queue | `pages/review_queue.py` |
| **Investigate** | Case Detail | `pages/case_detail.py` |
| **Investigate** | Ledger | `pages/ledger.py` |
| **Governance** | Data Quality | `pages/data_quality.py` |
| **Governance** | Audit Report | `pages/audit_report.py` |

Default landing page: Overview. Each page has an icon and a stable URL path (`overview`, `merchants`, `queue`, `case`, `ledger`, `data-quality`, `audit-report`). Cross-page jumps (for example "Open full case") use `st.switch_page` after setting `st.session_state["selected_payment_id"]`.

### 3.5 Standard page template (every page follows this order)

1. **Page title and one-line purpose** (`st.title` + `st.caption`).
2. **Filter summary line** ("Filters active: N" with Clear button) when the page is filter-aware.
3. **KPI strip** (only where relevant).
4. **Main content** (charts and/or table), each block under a `st.subheader` with a one-line caption explaining what it shows.
5. **Supporting detail** in `st.expander` or `st.tabs` (never an endless scroll).
6. **Actions / downloads** at the bottom of the block they act on, not scattered.
7. **Empty state** handled at the top of each block: friendly message, no exception.

Use consistent layout: wide mode, a max of 4 KPI cards per row, a max of 2 charts per row, tables full width, same spacing and the same colour map everywhere.

### 3.6 Documentation files (must exist and be accurate, not placeholders)
- `README.md`: purpose; screenshot placeholders; setup; run steps; page-by-page guide following the navigation table above; folder map copied from 3.1; limitations.
- `docs/ARCHITECTURE.md`: end-to-end data flow (raw files, clean, reconcile, rules, score, SQLite, UI) as a Mermaid diagram plus a table of module responsibilities and the layering in 3.2.
- `docs/DATA_DICTIONARY.md`: generated by hand from Section 4 and Section 8; one table per entity.
- `docs/RULES.md`: copied from Section 7 with one worked example per rule.
- `DECISIONS.md`: running log; create it even if empty at first (with a header).

## 4. Data Design

### 4.1 Source

Fully synthetic and generated locally by `pipeline/generate_data.py` using `random.Random(seed)` and `numpy.random.default_rng(seed)`. Default seed = **42**. Same seed must produce byte-identical files. Window: **2026-09-01 00:00:00 to 2026-10-31 23:59:59 (UTC)**. Currency: INR only.

### 4.2 Volumes (target; exact counts need not match, but stay within ±10%)

| Entity | Count |
|---|---|
| Customers | 300 |
| Merchants | 25 |
| Devices | 400 |
| Payments (distinct `payment_id`) | ~5,000 |
| Event rows (before cleaning) | ~8,000 |
| Refund rows | ~700 |

### 4.3 Raw file schemas (`data/raw/`)

**`customers.csv`**
`customer_id, full_name, country, home_city, signup_date, kyc_tier`
- `kyc_tier` ∈ {BASIC, STANDARD, FULL}

**`merchants.csv`**
`merchant_id, merchant_name, category, country, risk_tier, onboarded_date, avg_ticket_rupees`
- `category` ∈ {GROCERY, ELECTRONICS, TRAVEL, FOOD_DELIVERY, FASHION, GAMING, UTILITIES, EDUCATION}
- `risk_tier` ∈ {LOW, MEDIUM, HIGH}

**`transactions.csv`** (one row per payment *event*, not per payment)
`event_id, payment_id, event_type, attempt_no, event_ts, customer_id, merchant_id, amount, currency, idempotency_key, device_id, payment_method, channel, source_system`
- `event_type` ∈ {AUTH, CAPTURE, VOID, FAIL}
- `payment_method` ∈ {CARD, UPI, NETBANKING, WALLET}
- `channel` ∈ {WEB, APP, POS}
- `source_system` ∈ {GATEWAY, ACQUIRER, WEBHOOK}
- `amount` is rupee decimal text (e.g. `1250.00`, sometimes `"1,250.00"`)

**`refunds.csv`**
`refund_id, payment_id, refund_ts, refund_amount, reason_code, refund_status, initiated_by`
- `reason_code` ∈ {CUSTOMER_REQUEST, DEFECTIVE, NOT_DELIVERED, DUPLICATE_CHARGE, FRAUD_CLAIM, OTHER, (blank)}
- `refund_status` ∈ {PENDING, COMPLETED, FAILED}
- `initiated_by` ∈ {CUSTOMER, MERCHANT, SUPPORT}

**`payment_status.csv`** (the status the downstream system *reports*; this is what we reconcile against)
`payment_id, reported_status, status_ts, settled_amount`
- `reported_status` ∈ {SETTLED, FAILED, VOIDED, PENDING, REFUNDED, PARTIALLY_REFUNDED}

**`device_summary.csv`**
`device_id, first_seen, distinct_customers_30d, distinct_cards_30d, txn_count_30d, failed_ratio_30d, os, country`

**`anomaly_truth.csv`** (generator output used **only by tests and the optional "validation" panel**; the pipeline itself must never read it)
`payment_id, anomaly_type`

### 4.4 Normal behaviour the generator must model (this is "routine")

Routine patterns must be present in volume so the system has to tell them apart from real problems:

| Routine pattern | Approx. count | What it looks like |
|---|---|---|
| Normal AUTH then CAPTURE, no refund | ~3,500 payments | Reported SETTLED, settled = captured |
| Exact duplicate event rows | ~250 | Same `event_id` repeated (webhook re-delivery) |
| Idempotent re-delivery | ~300 | Different `event_id`, same `idempotency_key`, same payment, same event type, within 24h |
| Successful retry | ~600 payments | FAIL on attempt 1 (and sometimes 2), then AUTH+CAPTURE succeeds; one capture only |
| Legit partial refund | ~400 payments | One or two COMPLETED refunds, total < captured; reported PARTIALLY_REFUNDED |
| Legit full refund | ~120 payments | Total refunds = captured; reported REFUNDED |
| Failed payment, no capture | ~300 payments | Final FAIL, reported FAILED |
| Voided auth | ~100 payments | AUTH then VOID; reported VOIDED |
| Failed/pending refunds | ~60 refunds | `refund_status` FAILED or PENDING; these do **not** reduce net |

### 4.5 Injected anomalies (each on **distinct** payments unless stated)

| Code | Injection | Count |
|---|---|---|
| `DUPLICATE_CAPTURE` | Two CAPTURE events on one payment, different `event_id` **and different** `idempotency_key`, both amounts equal, minutes apart | 40 |
| `OVER_REFUND` | Completed refunds sum to more than captured | 30 |
| `REFUND_NO_CAPTURE` | COMPLETED refund on a payment with no capture (FAIL/VOID/AUTH-only) | 25 |
| `STATUS_MISMATCH` | `reported_status` contradicts the lifecycle (e.g. SETTLED while only FAIL; FAILED though captured; SETTLED though fully refunded) | 35 |
| `SETTLED_AMOUNT_MISMATCH` | `settled_amount` differs from captured by more than ₹1 | 20 |
| `DOUBLE_CHARGE_PAIR` | Two **different** payments, same customer + merchant + amount, both captured within 5 minutes (counts as 20 pairs = 40 payments) | 20 pairs |
| `RETRY_STORM` | 4 to 7 attempts on one payment within 10 minutes | 12 |
| `REFUND_VELOCITY` | One customer with 3+ completed refunds within 24 hours (use 6 customers) | 6 customers |
| `SHARED_DEVICE` | 15 devices each used by 5+ distinct customers in 30 days (device summary and events must agree) | 15 devices |
| `AMOUNT_OUTLIER` | Capture amount far above that merchant's normal range | 25 |
| `STUCK_AUTH` | AUTH older than 3 days, no capture/void/fail, reported PENDING | 20 |
| `MERCHANT_REFUND_SPIKE` | 2 merchants with refund rate at least 3x portfolio median | 2 merchants |

Write each injected payment to `anomaly_truth.csv`. Anomalies must not accidentally overlap; keep injected payments distinct, except that device/customer/merchant-level anomalies naturally touch many payments (list the affected payment_ids for those too).

### 4.6 Noise the generator must add to raw files (so cleaning is real)

| Problem | Where | Rate |
|---|---|---|
| Leading/trailing whitespace and mixed case in IDs (`" cust_0012 "`, `"Pay_000345"`) | all ID columns | ~3% of rows |
| Mixed timestamp formats: `YYYY-MM-DD HH:MM:SS`, ISO with `Z`, `DD/MM/YYYY HH:MM` | `event_ts`, `refund_ts`, `status_ts` | ~15% each non-default |
| Amounts as `"1,250.00"` text or with `₹` prefix | `amount`, `refund_amount`, `settled_amount`, `avg_ticket_rupees` | ~5% |
| Currency casing / spaces (`"inr"`, `" INR"`) | `currency` | ~4% |
| Missing `merchant_id` or `device_id` | `transactions.csv` | ~1% merchant (unfixable by lookup unless payment has another event with it), ~3% device |
| Blank `reason_code` | `refunds.csv` | ~8% |
| Negative or zero amount | `amount` | 5 rows (to be rejected) |
| Orphans: refund/status rows whose `payment_id` has no events | refunds, status | ~10 rows each |
| Unparseable timestamp (`"N/A"`) | transactions | 5 rows (to be rejected) |

---

## 5. Cleaning Rules (`pipeline/clean.py`)

Every action must be recorded in table `dq_log` (`step, rule, entity, record_key, action, detail`). Maintain a row-conservation count per file: `raw_rows = kept_rows + dropped_duplicates + rejected_rows`. This invariant is tested.

### 5.1 Standardisation
1. **IDs:** `strip()`, `upper()` for `customer_id`, `merchant_id`, `payment_id`, `device_id`, `event_id`, `refund_id`. Empty string becomes NULL.
2. **Timestamps:** parse with **explicit formats only** (never `dayfirst` guessing). Try in order: `%Y-%m-%dT%H:%M:%SZ`, `%Y-%m-%d %H:%M:%S`, `%d/%m/%Y %H:%M`. Store as UTC ISO string `YYYY-MM-DD HH:MM:SS`. Unparseable is rejected and logged.
3. **Amounts:** remove `₹` and `,`, parse with `Decimal`, convert to integer paise. Amount <= 0 on transactions or refunds is rejected and logged.
4. **Currency:** `strip().upper()`. Anything other than `INR` is rejected and logged.
5. **Enums:** `strip().upper()` and validate against allowed values; invalid values rejected and logged.

### 5.2 Missing values
- Missing `merchant_id`: fill from another event of the same `payment_id` if exactly one distinct non-null value exists; otherwise set `UNKNOWN_MERCHANT`, log, and keep the row.
- Missing `device_id`: leave NULL (do not impute); log count only.
- Blank `reason_code`: set `UNSPECIFIED`.

### 5.3 Deduplication (three distinct levels, applied in this order)

| Level | Definition | Action | Scored? |
|---|---|---|---|
| L1 Exact duplicate | Same `event_id`, or identical on (`payment_id`, `event_type`, `attempt_no`, `event_ts`, `amount_minor`) | Drop later copies; log `EXACT_DUPLICATE` | No (routine) |
| L2 Idempotent re-delivery | Same `idempotency_key` + `payment_id` + `event_type`, different `event_id`, within 24 h | Keep earliest; log `IDEMPOTENT_REDELIVERY` | No (routine) |
| L3 Suspicious duplicate | Everything else that looks duplicated (e.g. second CAPTURE with a **different** idempotency key) | **Do not drop.** Passed to reconciliation, which flags it | Yes (R01 / R06) |

Keep the earliest by `event_ts`, tie-break by lowest `event_id`.

### 5.4 Orphans
Refund and status rows whose `payment_id` is absent from cleaned events are **moved to table `orphans`** (not silently deleted) and shown on the Data Quality page. Refund orphans are reviewed as a finding `ORPHAN_REFUND` (see Section 7, R13).

### 5.5 Output tables (staging)
`stg_events`, `stg_refunds`, `stg_status`, `dim_customers`, `dim_merchants`, `dim_devices`, `dq_log`, `orphans`, `events_dropped`.

---

## 6. Reconciliation Logic (`pipeline/reconcile.py`)

Produce **exactly one row per `payment_id`** in `ledger`.

### 6.1 Per-payment derivation

Let events be the cleaned events of a payment sorted by (`event_ts`, `event_id`).

- `first_event_ts`, `last_event_ts`
- `attempt_count` = max `attempt_no` (or count of distinct attempts if gaps exist)
- `fail_count` = number of FAIL events
- `capture_events` = list of CAPTURE events
- `capture_count` = number of CAPTURE events
- `authorized_minor` = amount of earliest AUTH (0 if none)
- `captured_minor` = amount of the **first** CAPTURE (0 if none). Extra captures are *not* counted as legitimate captured money.
- `extra_capture_minor` = sum of amounts of CAPTURE events after the first
- `refunded_minor` = sum of `refund_amount_minor` where `refund_status = 'COMPLETED'`
- `pending_refund_minor` = sum where status `PENDING` (informational only)
- `net_minor` = `captured_minor - refunded_minor` (may be negative; that is the point)
- `reported_status`, `settled_minor` from `payment_status` (NULL if absent)

### 6.2 Expected lifecycle state (derive in this priority order)

```
1. captured_minor > 0:
     refunded_minor == 0                     -> SETTLED
     0 < refunded_minor < captured_minor     -> PARTIALLY_REFUNDED
     refunded_minor == captured_minor        -> REFUNDED
     refunded_minor > captured_minor         -> OVER_REFUNDED
2. else if any VOID event                    -> VOIDED
3. else if last event is FAIL (no later AUTH) -> FAILED
4. else if AUTH exists and (data_end - first AUTH) > 3 days -> STUCK_AUTH
5. else if AUTH exists                       -> PENDING
6. else                                      -> UNKNOWN
```
`data_end` = `2026-10-31 23:59:59` (fixed constant in `config.py`, not "now").

### 6.3 Comparison with reported status

Mapping from expected state to allowed reported values:

| Expected | Allowed `reported_status` |
|---|---|
| SETTLED | SETTLED |
| PARTIALLY_REFUNDED | PARTIALLY_REFUNDED (also accept SETTLED **only** if all refunds are PENDING) |
| REFUNDED | REFUNDED |
| OVER_REFUNDED | REFUNDED, PARTIALLY_REFUNDED (the break is the over-refund itself) |
| VOIDED | VOIDED |
| FAILED | FAILED |
| STUCK_AUTH / PENDING | PENDING |
| UNKNOWN | any |

If `reported_status` is not allowed: `status_mismatch = 1`. If no status row exists for a payment with events: `status_missing = 1`.

Amount check: for expected SETTLED / PARTIALLY_REFUNDED / REFUNDED, `settled_minor` should equal `captured_minor`; mismatch if `abs(settled_minor - captured_minor) > 100` (₹1 tolerance, in `config.py`). Set `settled_mismatch = 1`.

### 6.4 Ledger columns

`payment_id, customer_id, merchant_id, device_id, payment_method, channel, first_event_ts, last_event_ts, attempt_count, fail_count, capture_count, authorized_minor, captured_minor, extra_capture_minor, refunded_minor, pending_refund_minor, net_minor, expected_state, reported_status, settled_minor, status_mismatch, status_missing, settled_mismatch, over_refund_minor, refund_without_capture_minor, is_retry_success, recon_flags`

- `over_refund_minor` = `max(0, refunded_minor - captured_minor)` when `captured_minor > 0`
- `refund_without_capture_minor` = `refunded_minor` when `captured_minor == 0`
- `is_retry_success` = `fail_count >= 1 AND capture_count >= 1` (routine, never a finding by itself)
- `recon_flags` = comma-separated list of the break names above

### 6.5 Cross-payment checks (computed after the ledger)

- **Possible double charge:** two distinct payments with same `customer_id`, `merchant_id`, `captured_minor` (both > 0), captured within 5 minutes (`config.DOUBLE_CHARGE_WINDOW_MIN`). Mark both payments. Do not flag when the *same* payment has a retry chain (that is routine).
- **Retry storm:** a single payment with `attempt_count >= 4` and all attempts within 10 minutes.

---

## 7. Anomaly Rules and Scoring (`pipeline/rules.py`, `pipeline/score.py`)

Each rule produces zero or one **finding** per payment. A finding stores: `payment_id, rule_id, rule_name, points, exposure_minor, evidence_json, explanation`.

`explanation` is a human sentence built from real numbers, e.g.
*"Payment captured twice (₹1,250.00 at 10:02:11 and 10:04:36) with different idempotency keys. Extra capture of ₹1,250.00 may be a double charge."*

### 7.1 Rule table (all thresholds live in `config.py`)

| ID | Name | Condition | Points | Exposure |
|---|---|---|---|---|
| R01 | DUPLICATE_CAPTURE | `capture_count >= 2` after L1/L2 dedupe | 40 | `extra_capture_minor` |
| R02 | OVER_REFUND | `over_refund_minor > 0` | 45 | `over_refund_minor` |
| R03 | REFUND_WITHOUT_CAPTURE | `refund_without_capture_minor > 0` | 40 | `refund_without_capture_minor` |
| R04 | STATUS_MISMATCH | `status_mismatch = 1` | 25 | `captured_minor` (or `authorized_minor` if 0) |
| R05 | SETTLED_AMOUNT_MISMATCH | `settled_mismatch = 1` | 25 | `abs(settled - captured)` |
| R06 | POSSIBLE_DOUBLE_CHARGE | cross-payment match (6.5) | 30 | `captured_minor` of the later payment |
| R07 | RETRY_STORM | 4+ attempts within 10 min | 15 | 0 |
| R08 | REFUND_VELOCITY | customer has 3+ COMPLETED refunds in any rolling 24 h | 20 | sum of those refunds |
| R09 | SHARED_DEVICE | device used by 5+ distinct customers in 30 d (from `device_summary`, cross-checked with events) | 20 | 0 |
| R10 | AMOUNT_OUTLIER | capture amount robust z-score > 3.5 vs its merchant (median/MAD; skip merchants with < 20 captures) | 10 | 0 |
| R11 | STUCK_AUTH | expected state STUCK_AUTH | 10 | `authorized_minor` |
| R12 | MERCHANT_REFUND_SPIKE | merchant refund rate >= 3x portfolio median and merchant has >= 40 captured payments; applies to that merchant's refunded payments | 10 | 0 |
| R13 | ORPHAN_REFUND | refund row with no matching payment (from `orphans`; payment_id is the orphan id) | 20 | refund amount |

Robust z = `0.6745 * (x - median) / MAD`; if `MAD == 0`, skip.

### 7.2 Routine items (explicit, zero points, visible in the UI)

These must **not** create findings but are counted and shown (Data Quality page and Overview "explained routine" card):
- L1 exact duplicates, L2 idempotent re-deliveries
- Successful retries (`is_retry_success = 1`) with exactly one capture
- Legit partial and full refunds that reconcile
- Failed refunds / pending refunds that do not affect net

### 7.3 Score and rank

```
risk_score  = min(100, sum(points of distinct rules fired))
severity    = CRITICAL (>=70) | HIGH (40-69) | MEDIUM (20-39) | LOW (1-19) | ROUTINE (0)
exposure    = sum(exposure_minor of fired rules)  (never counts the same money twice:
              if R01 and R04 both fire on a payment, take max exposure across rules per payment)
priority    = sort by risk_score DESC, exposure DESC, payment_id ASC
```
`rank` is 1..N over the review queue. **Default queue membership:** `risk_score >= 20`. The UI slider can lower this to 1.

Store `review_queue` as a SQL **view** over `ledger JOIN findings` aggregates, plus a table `review_decisions` (Section 8.3).

> Explainability requirement: for every queue row, the UI must be able to list every rule that fired, its points, and its evidence, with no hidden contributions to the score.

---

## 8. Storage (`pipeline/store.py`)

### 8.1 Tables

```
dim_customers(customer_id PK, full_name, country, home_city, signup_date, kyc_tier)
dim_merchants(merchant_id PK, merchant_name, category, country, risk_tier, onboarded_date, avg_ticket_minor)
dim_devices(device_id PK, first_seen, distinct_customers_30d, distinct_cards_30d, txn_count_30d, failed_ratio_30d, os, country)
stg_events(event_id PK, payment_id, event_type, attempt_no, event_ts, customer_id, merchant_id, amount_minor, idempotency_key, device_id, payment_method, channel, source_system)
events_dropped(event_id, payment_id, drop_reason, kept_event_id)
stg_refunds(refund_id PK, payment_id, refund_ts, refund_amount_minor, reason_code, refund_status, initiated_by)
stg_status(payment_id PK, reported_status, status_ts, settled_minor)
orphans(source, record_key, payment_id, detail)
dq_log(id PK, step, rule, entity, record_key, action, detail)
ledger(...columns from 6.4..., payment_id PK)
findings(id PK, payment_id, rule_id, rule_name, points, exposure_minor, evidence_json, explanation)
review_decisions(id PK, payment_id, decision, reviewer, note, decided_at)
pipeline_runs(run_id PK, seed, started_at, finished_at, raw_rows_json, kept_rows_json)
```
Indexes: `stg_events(payment_id)`, `stg_refunds(payment_id)`, `findings(payment_id)`, `ledger(merchant_id)`, `ledger(customer_id)`, `ledger(device_id)`.

### 8.2 View

```sql
CREATE VIEW review_queue AS
SELECT l.payment_id, l.customer_id, l.merchant_id, l.device_id,
       l.captured_minor, l.refunded_minor, l.net_minor, l.expected_state, l.reported_status,
       MIN(100, SUM(f.points)) AS risk_score,
       COUNT(DISTINCT f.rule_id) AS rules_fired,
       GROUP_CONCAT(DISTINCT f.rule_name) AS rule_names,
       MAX(f.exposure_minor) AS exposure_minor
FROM ledger l JOIN findings f USING (payment_id)
GROUP BY l.payment_id;
```
(Ranking and severity are computed in query/pandas on top of this; the latest decision per payment is joined from `review_decisions`.)

> Note on exposure: the `MAX` per payment follows the rule in 7.3. Use the same logic in `score.py` and in the view; a test must confirm they agree.

### 8.3 Reviewer decisions
Allowed `decision`: `CONFIRMED_ISSUE`, `FALSE_POSITIVE`, `NEEDS_ESCALATION`, `NEEDS_MORE_INFO`. A payment's **current status** is its latest decision (by `decided_at`, then `id`). New decisions append rows; never overwrite (audit trail). Re-running the pipeline **must not delete** `review_decisions`.

### 8.4 Query helpers
`store.py` exposes functions that return DataFrames, e.g. `get_ledger(filters)`, `get_queue(min_score, filters)`, `get_case(payment_id)` (returns events, refunds, status, findings, device row, customer row, merchant row, decisions), `get_merchant_stats()`, `get_device_stats()`, `get_dq_summary()`. Use **parameterised SQL** (`?` placeholders) everywhere.

---

## 9. Summary Measures (`pipeline/measures.py`)

Implement all of these. Each must be computed from the database and shown with its definition on hover/caption.

| # | Measure | Definition |
|---|---|---|
| M1 | **Reconciliation break rate** | payments with at least one of {status_mismatch, status_missing, settled_mismatch, capture_count>=2, over_refund, refund_without_capture} / total payments with events |
| M2 | **Money at risk (₹)** | sum of per-payment `exposure` for queue payments with score >= 20 (7.3 exposure rule) |
| M3 | **Retry success rate** | payments with `fail_count >= 1` and `capture_count >= 1` / payments with `fail_count >= 1` |
| M4 | **Refund rate (value)**, overall and per merchant | `sum(refunded_minor) / sum(captured_minor)` |
| M5 | **Partial-refund share** | payments in PARTIALLY_REFUNDED / payments with any completed refund |
| M6 | **Duplicate noise removed** | count of L1 + L2 drops, and % of raw event rows |
| M7 | **Review load** | queue size at default threshold, with counts by severity |
| M8 | **Detection quality (dev panel only)** | precision and recall of queue vs `anomaly_truth.csv`, per anomaly type. Hidden behind a sidebar toggle "Show validation (uses synthetic truth)". |

### 9.1 Required interpretation text (auto-generated from the numbers, then editable in the report)

A short paragraph (4 to 8 sentences) that states, using the real values: break rate, where the money at risk concentrates (top 3 merchants), what share of apparent anomalies was routine noise (M6, M3, M5), and which rule types dominate the queue. Template with placeholders; never hard-code numbers.

---

## 10. User Interface (fully interactive)

Streamlit multipage app (navigation, grouping and page template defined in Sections 3.4 and 3.5), wide layout, consistent sidebar. State is kept in `st.session_state`; the selected `payment_id` is shared across pages so clicking an item anywhere opens the same case.

### 10.1 Global sidebar (on every page)
- **Date range** (event date), **Merchant** multiselect, **Merchant category** multiselect, **Payment method** multiselect, **Channel** multiselect, **Severity** multiselect.
- **"Re-run pipeline"** button with a **seed** number input and a confirm checkbox; shows a spinner and a success/failure message. Must preserve `review_decisions`.
- **"Show validation"** toggle (M8), off by default.
- Filters apply to Overview, Ledger, Queue and Merchants/Devices. Show a small "Filters active: N" caption with a **Clear filters** button.

### 10.2 Page: Overview (dashboard)
- **KPI row** (clickable-looking cards with help text): Total payments, Captured value, Net value, Break rate (M1), Money at risk (M2), Queue size (M7), Retry success rate (M3).
- **Charts (Plotly, all with hover tooltips):**
  1. Daily captured vs refunded value (line/area) with anomaly-count bars on a secondary axis.
  2. Lifecycle state distribution (bar), expected vs reported side by side.
  3. Findings by rule (horizontal bar, sorted); **clicking a bar sets a rule filter** and jumps to Review Queue.
  4. Money at risk by merchant (top 10 bar); clicking opens Merchants page for that merchant.
  5. Severity donut.
  6. Heatmap: hour of day x weekday of anomaly findings.
- **"Routine vs investigate" card:** counts of L1, L2, successful retries, legit partial refunds (routine) next to queue size (investigate). This is the headline story.
- **Interpretation box** (Section 9.1).

### 10.3 Page: Ledger
- Table of the reconciled ledger (server-side filtered), sortable, with money formatted in rupees (keep underlying numbers numeric for sorting).
- Quick toggles: "Only breaks", "Only retries", "Only refunded", "Net < 0".
- Search box by `payment_id`, `customer_id` or `merchant_id`.
- Row click (single-row selection) shows an **inline detail drawer** below: event timeline, refunds, reported status vs expected state with a green/red badge, and a **"Open full case"** button.
- **Download CSV** of the current filtered view.

### 10.4 Page: Review Queue
- Ranked table: rank, payment_id, risk score (progress bar column), severity (colour badge), rules fired (chips/text), exposure, customer, merchant, current decision status.
- Controls: **minimum score slider** (1 to 100, default 20), rule multiselect, decision-status filter (Unreviewed / Confirmed / False positive / Escalated / Needs info), sort selector.
- **Bulk actions:** select multiple rows, apply a decision with a note (writes one `review_decisions` row per payment).
- Row selection opens **Case Detail**.
- **Download CSV** of the current queue.
- Show "N shown of M in queue" and the share reviewed.

### 10.5 Page: Case Detail (the "inspect supporting records" requirement)
For the selected `payment_id` (also reachable by typing an ID in a search box on this page):
1. **Header:** payment_id, severity badge, risk score, exposure, expected vs reported state, current decision.
2. **Why it is flagged:** one card per fired rule showing points, the plain-language explanation and the evidence values. The sum of points shown must equal the score (cap shown explicitly if applied).
3. **Timeline:** Plotly timeline/scatter of every event and refund in time order with type and amount; hover shows IDs and idempotency keys.
4. **Raw supporting records (tabs):** Events (cleaned), Events dropped as duplicates (with reason and which event was kept), Refunds, Reported status, **Raw rows as they appeared in the source files** (include a `source_row` reference captured during cleaning so this works).
5. **Context:** customer profile, merchant profile (with its refund rate vs portfolio median), device summary (and other customers seen on that device), plus **"Other payments by this customer/merchant/device"** mini-tables.
6. **Decision form:** decision select, reviewer name, note, Submit. After submit, show the history table (append-only) and a success message.

### 10.6 Page: Merchants & Devices
- Merchant table with captured value, refund rate (M4), break rate, findings count, money at risk; select a merchant for a drill-down chart (daily refund rate vs portfolio median) and its flagged payments.
- Device table with distinct customers, failed ratio, linked flagged payments; select a device for the list of customers who used it.
- Customer view: refunds in the last 24 h windows (R08 evidence).

### 10.7 Page: Data Quality
- Waterfall/bar: raw rows, exact duplicates dropped, idempotent re-deliveries dropped, rejected, kept (per file).
- `dq_log` table, filterable by step/rule/action.
- Orphans table.
- Invariant results panel (green/red) from `test_invariants` logic (re-implemented as runtime checks in `store.py`).

### 10.8 Page: Audit Report
- Generated from the database at view time: scope (date range, counts), pipeline run info (seed, timestamp), data-quality actions, summary measures M1 to M7 with definitions, interpretation, rule catalogue (ID, condition, points), top 20 queue items with explanations, reviewer decision summary (counts, who decided what, when), and a limitations section.
- **Download as Markdown and as HTML** (self-contained HTML, inline CSS).
- The report text must come from computed values only.

### 10.9 UI quality bar
- No page may crash on empty filters; show a friendly "No records match these filters" message.
- Cache DB reads with `st.cache_data` keyed on `pipeline_runs.run_id` and filter arguments; clear the cache after a decision is submitted or the pipeline re-runs.
- Consistent colours: CRITICAL dark red, HIGH orange, MEDIUM amber, LOW blue-grey, ROUTINE green-grey. Do not rely on colour alone (include text labels).
- Money displayed in rupees with two decimals; counts with thousands separators.
- Every chart has a title, axis labels and a one-line caption explaining what it shows.

---

## 11. Audit Report Contents (template)

```
# Payment Anomaly & Refund Audit Report
Generated: <timestamp>   Pipeline run: <run_id>, seed <seed>
Scope: <date range>, <N> payments, <N> events (raw) -> <N> (clean)

1. Executive summary (interpretation paragraph from 9.1)
2. Summary measures (M1 to M7 table with definitions)
3. Data quality actions (counts by rule)
4. Reconciliation results (state distribution; breaks by type)
5. Review queue (top 20, with explanations)
6. Merchant and device observations
7. Reviewer decisions to date
8. Method and rule catalogue
9. Limitations (synthetic data; rule-based, not a fraud model; thresholds are configurable and untuned on real data)
```

---

## 12. Configuration (`config.py`)

Single source of truth. Include at least:

```python
SEED_DEFAULT = 42
DATA_START = "2026-09-01 00:00:00"
DATA_END   = "2026-10-31 23:59:59"
IDEMPOTENT_WINDOW_HOURS = 24
DOUBLE_CHARGE_WINDOW_MIN = 5
RETRY_STORM_MIN_ATTEMPTS = 4
RETRY_STORM_WINDOW_MIN = 10
REFUND_VELOCITY_COUNT = 3
REFUND_VELOCITY_WINDOW_HOURS = 24
SHARED_DEVICE_MIN_CUSTOMERS = 5
OUTLIER_Z = 3.5
OUTLIER_MIN_MERCHANT_CAPTURES = 20
STUCK_AUTH_DAYS = 3
SETTLED_TOLERANCE_MINOR = 100
MERCHANT_SPIKE_MULTIPLE = 3
MERCHANT_SPIKE_MIN_CAPTURES = 40
QUEUE_DEFAULT_MIN_SCORE = 20
POINTS = {"R01":40,"R02":45,"R03":40,"R04":25,"R05":25,"R06":30,
          "R07":15,"R08":20,"R09":20,"R10":10,"R11":10,"R12":10,"R13":20}
SEVERITY_BANDS = [("CRITICAL",70),("HIGH",40),("MEDIUM",20),("LOW",1)]
```
No magic numbers elsewhere in the code.

---

## 13. Correctness Checks ("no mistakes" protocol)

No spec can guarantee zero defects, so this project is built to **prove** correctness with invariants and tests. All must pass before the work is called done.

### 13.1 Invariants (run in tests and at runtime on the Data Quality page)
1. **Row conservation** per file: `raw = kept + dropped_duplicates + rejected` (and `orphans` accounted separately for refunds/status).
2. `ledger` has exactly one row per distinct `payment_id` in `stg_events`; `payment_id` is unique.
3. `net_minor == captured_minor - refunded_minor` for every ledger row.
4. `refunded_minor` equals the sum of COMPLETED refunds in `stg_refunds` for that payment; the grand total matches.
5. `sum(ledger.captured_minor)` equals the sum of first-capture amounts, and `extra_capture_minor` accounts for all remaining capture events (no money lost or double counted).
6. All money columns are integers; none are NULL (use 0).
7. Every finding's `payment_id` exists in `ledger` (R13 orphans excluded and kept in their own handling) and every `rule_id` is in `config.POINTS`.
8. `risk_score == min(100, sum(points))` for each queue payment, recomputed independently in the test.
9. Queue ranking is sorted by (score desc, exposure desc, payment_id asc) with no ties out of order.
10. Deterministic: running the pipeline twice with the same seed gives identical `ledger` and `findings` (compare hashes).
11. Review decisions survive a pipeline re-run.
12. No float arithmetic on money: grep the code for `float(` in the money path and fail the test if found.
13. Structure checks (in `test_invariants.py`): no file in `pipeline/` imports `streamlit`; no file in `pages/` contains the strings `SELECT `, `INSERT ` or `sqlite3`; every page module defines `render`; every module has a docstring.

### 13.2 Unit tests (minimum list; each as a small hand-built DataFrame)
- **clean:** whitespace/case IDs normalised; `"1,250.00"` and `"₹1,250.00"` become `125000`; `"03/09/2026 14:22"` becomes `2026-09-03 14:22:00` (day-first by explicit format, so 03/09 = 3 Sept); zero/negative amount rejected; `"N/A"` timestamp rejected; non-INR rejected; L1 exact duplicate dropped; L2 idempotent re-delivery dropped; L3 (second capture, different key) **kept**.
- **reconcile:** AUTH+CAPTURE gives SETTLED; one partial refund gives PARTIALLY_REFUNDED; refund equal to capture gives REFUNDED; refund above capture gives OVER_REFUNDED with correct `over_refund_minor`; PENDING/FAILED refunds do **not** reduce net; FAIL then AUTH+CAPTURE gives `is_retry_success = 1` and no flags; two captures gives `capture_count = 2` and `extra_capture_minor` correct; auth older than 3 days gives STUCK_AUTH.
- **rules:** each rule fires on a crafted positive case **and does not** fire on a crafted near-miss (e.g. 3 attempts, 4 attempts in 11 minutes, double-charge at 5:01 minutes, device with 4 customers, MAD = 0).
- **score:** cap at 100 works; severity band edges (19/20/39/40/69/70); exposure uses max not sum; routine items score 0.
- **store:** parameterised queries; decision history append-only and latest-wins.

### 13.3 End-to-end acceptance test (`test_end_to_end.py`)
With seed 42:
- Pipeline completes in under 60 seconds.
- Every injected hard-break type has **recall >= 0.90** against `anomaly_truth.csv` (R01 to R05, R11).
- Queue precision at score >= 20 is **>= 0.70** overall.
- Zero routine-only payments (L1/L2/successful retry/legit refund with no other flag) appear in the queue. This is the "distinguishes routine from investigate" proof.
- If a target is missed, adjust thresholds/weights in `config.py` and document the change in `DECISIONS.md`; do not special-case the seed.

### 13.4 Manual UI checklist (tick each; write results into `README.md`)
- [ ] Every sidebar filter changes numbers on all affected pages and "Clear filters" resets them.
- [ ] Clicking a rule bar on Overview opens the queue filtered to that rule.
- [ ] Selecting a queue row opens the right Case Detail; the points shown sum to the score.
- [ ] Submitting a decision adds a history row, updates the queue status, and survives "Re-run pipeline".
- [ ] Bulk decision on 3 rows creates exactly 3 history rows.
- [ ] CSV downloads open correctly and match the on-screen rows.
- [ ] Audit report downloads as both `.md` and `.html` and the numbers match the Overview.
- [ ] Empty filter combination shows the friendly message, not an error.
- [ ] Browser refresh keeps data (it is in SQLite), decisions persist.
- [ ] No console errors or Streamlit exception banners on any page.
- [ ] Sidebar navigation shows exactly the three groups and seven pages from 3.4, in that order.
- [ ] Every page follows the template in 3.5 (title, caption, filters line, blocks with captions, empty states).
- [ ] No file outside the 3.1 layout exists; no page file contains SQL; no `pipeline/` file imports Streamlit (check with grep).
- [ ] Colours, number formats and badge styles look identical across pages.

---

## 14. Non-Functional Requirements
- Full pipeline run under 60 s; page loads under 3 s after caching.
- No network calls at runtime. The app works offline once dependencies are installed.
- No real personal data; names in `customers.csv` are generated and fake.
- Code is typed where practical, functions are small, each module has a docstring explaining its role.
- `README.md` covers: purpose, setup, run steps, data description, rule catalogue, measures, screenshots placeholder, limitations.

---

## 15. Build Order for Antigravity (do in order; verify before continuing)

| Phase | Build | Verify |
|---|---|---|
| 1 | Create the full folder tree from 3.1 (empty modules with docstrings, `__init__.py` files, `.gitignore`, `.streamlit/config.toml`), `config.py`, `requirements.txt`, stub `app.py` with the grouped navigation from 3.4 and seven placeholder pages that each follow the page template from 3.5 | `pip install` works; imports succeed; app launches and all seven nav entries open without error; folder tree matches 3.1 exactly |
| 2 | `generate_data.py` with routine + injected anomalies + noise + `anomaly_truth.csv` | Row counts within range; same seed gives identical files; truth file counts match 4.5 |
| 3 | `clean.py` + `dq_log` + orphans + `source_row` tracking | `test_clean.py`; row-conservation invariant |
| 4 | `store.py` schema + loaders | Tables and indexes exist; parameterised queries |
| 5 | `reconcile.py` | `test_reconcile.py`; invariants 2 to 6 |
| 6 | `rules.py` + `score.py` + `review_queue` view | `test_rules.py`; invariants 7 to 9 |
| 7 | `measures.py` | M1 to M8 compute; hand-check M1, M3, M4 on a tiny fixture |
| 8 | `run_pipeline.py` CLI and callable | Determinism (invariant 10); decisions preserved (11) |
| 9 | UI shell: `app.py`, sidebar, shared components | App launches; filters stored in session state |
| 10 | Overview page with all charts and interaction | Manual checklist items 1 and 2 |
| 11 | Ledger page | Row selection drawer; CSV download |
| 12 | Review Queue page with bulk actions | Checklist items 3 to 6 |
| 13 | Case Detail page including raw source rows | Points sum matches score; decision form works |
| 14 | Merchants & Devices page, Data Quality page | Drill-downs work; invariants panel green |
| 15 | `report.py` + Audit Report page | `.md` and `.html` downloads; numbers match Overview |
| 16 | End-to-end tests, `README.md`, `DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/DATA_DICTIONARY.md`, `docs/RULES.md`, `scripts/`, final manual checklist | All of Section 13 passes; docs match the code (every table, column and rule in the docs exists, and vice versa) |

### Definition of done
All pytest tests pass, the manual checklist is fully ticked, the app starts with `streamlit run app.py` on a fresh clone after the two run commands in Section 3, and the five deliverables in Section 1 exist and are reachable from the UI, and the repository layout, layering rules, naming conventions and documentation set in Section 3 are all satisfied.

---

## 16. Out of Scope
Real payment-network integrations, ML fraud models, authentication/login, multi-currency and FX, real-time streaming, and deployment infrastructure. If you add anything beyond this document, put it in `DECISIONS.md` and keep it from changing the behaviour specified above.
