# Data Dictionary

Comprehensive specification of all entities, tables, views, and columns across raw files, staging tables, the core ledger, and persistence schemas in SQLite (`payments.db`).

---

## 1. Raw Files (`data/raw/`)

### 1.1 `customers.csv`
| Column | Type | Nullable | Description | Example |
|---|---|---|---|---|
| `customer_id` | String | No | Unique customer identifier | `CUST_001` |
| `full_name` | String | No | Full name of the customer | `Aarav Sharma` |
| `country` | String | No | Country code (ISO 3166-1 alpha-2) | `IN` |
| `home_city` | String | No | Registered home city | `Mumbai` |
| `signup_date` | Date | No | Account creation date (`YYYY-MM-DD`) | `2025-04-12` |
| `kyc_tier` | String | No | Customer verification tier (`BASIC`, `STANDARD`, `FULL`) | `FULL` |

### 1.2 `merchants.csv`
| Column | Type | Nullable | Description | Example |
|---|---|---|---|---|
| `merchant_id` | String | No | Unique merchant identifier | `MERCH_01` |
| `merchant_name` | String | No | Registered trading name | `Apex Electronics` |
| `category` | String | No | Merchant business sector (`GROCERY`, `ELECTRONICS`, `TRAVEL`, `FOOD_DELIVERY`, `FASHION`, `GAMING`, `UTILITIES`, `EDUCATION`) | `ELECTRONICS` |
| `country` | String | No | Country of incorporation | `IN` |
| `risk_tier` | String | No | Underwriting risk tier (`LOW`, `MEDIUM`, `HIGH`) | `LOW` |
| `onboarded_date` | Date | No | Merchant onboarding date (`YYYY-MM-DD`) | `2024-01-15` |
| `avg_ticket_rupees` | Decimal Text | No | Expected average order value in INR | `2,450.00` |

### 1.3 `transactions.csv`
| Column | Type | Nullable | Description | Example |
|---|---|---|---|---|
| `event_id` | String | No | Unique event identifier | `EVT_00001` |
| `payment_id` | String | No | Transaction lifecycle identifier | `PAY_00001` |
| `event_type` | String | No | Event stage (`AUTH`, `CAPTURE`, `VOID`, `FAIL`) | `AUTH` |
| `attempt_no` | Integer | No | Payment attempt sequence number | `1` |
| `event_ts` | String | No | Timestamp of event occurrence | `2026-09-01 10:14:22` |
| `customer_id` | String | No | Associated customer identifier | `CUST_042` |
| `merchant_id` | String | Yes | Associated merchant identifier | `MERCH_05` |
| `amount` | Decimal Text | No | Transaction value in INR decimal string | `1,250.00` |
| `currency` | String | No | Three-letter currency code (`INR`) | `INR` |
| `idempotency_key` | String | No | Client or webhook idempotency token | `IDEM_928192` |
| `device_id` | String | Yes | Client device identifier | `DEV_0182` |
| `payment_method` | String | No | Instrument used (`CARD`, `UPI`, `NETBANKING`, `WALLET`) | `UPI` |
| `channel` | String | No | Origination channel (`WEB`, `APP`, `POS`) | `APP` |
| `source_system` | String | No | Reporting source (`GATEWAY`, `ACQUIRER`, `WEBHOOK`) | `GATEWAY` |

### 1.4 `refunds.csv`
| Column | Type | Nullable | Description | Example |
|---|---|---|---|---|
| `refund_id` | String | No | Unique refund identifier | `REF_0001` |
| `payment_id` | String | No | Referenced payment identifier | `PAY_00001` |
| `refund_ts` | String | No | Timestamp of refund initiation | `2026-09-05 14:20:00` |
| `refund_amount` | Decimal Text | No | Refund amount in INR decimal string | `500.00` |
| `reason_code` | String | Yes | Reason for refund | `CUSTOMER_REQUEST` |
| `refund_status` | String | No | Processing status (`PENDING`, `COMPLETED`, `FAILED`) | `COMPLETED` |
| `initiated_by` | String | No | Refund actor (`CUSTOMER`, `MERCHANT`, `SUPPORT`) | `CUSTOMER` |

### 1.5 `payment_status.csv`
| Column | Type | Nullable | Description | Example |
|---|---|---|---|---|
| `payment_id` | String | No | Referenced payment identifier | `PAY_00001` |
| `reported_status` | String | No | Downstream reported state (`SETTLED`, `FAILED`, `VOIDED`, `PENDING`, `REFUNDED`, `PARTIALLY_REFUNDED`) | `SETTLED` |
| `status_ts` | String | No | Timestamp status was recorded | `2026-09-01 10:16:00` |
| `settled_amount` | Decimal Text | Yes | Downstream settled amount in INR decimal string | `1,250.00` |

### 1.6 `device_summary.csv`
| Column | Type | Nullable | Description | Example |
|---|---|---|---|---|
| `device_id` | String | No | Unique device identifier | `DEV_0001` |
| `first_seen` | String | No | Timestamp device first connected | `2026-01-10 08:00:00` |
| `distinct_customers_30d` | Integer | No | Count of distinct customers on device in last 30d | `2` |
| `distinct_cards_30d` | Integer | No | Count of distinct cards used on device in last 30d | `2` |
| `txn_count_30d` | Integer | No | Total transactions originating from device | `14` |
| `failed_ratio_30d` | Float | No | Proportion of failed payments on device (0.0 to 1.0) | `0.07` |
| `os` | String | No | Operating system (`Android`, `iOS`, `Windows`, `macOS`) | `Android` |
| `country` | String | No | Country code | `IN` |

---

## 2. Processed SQLite Tables (`payments.db`)

*Note: All monetary fields are strictly stored as integer paise (minor units).*

### 2.1 `dim_customers`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `customer_id` | TEXT | PRIMARY KEY | Cleaned customer identifier |
| `full_name` | TEXT | NOT NULL | Customer name |
| `country` | TEXT | NOT NULL | Country code |
| `home_city` | TEXT | NOT NULL | Customer registered city |
| `signup_date` | TEXT | NOT NULL | Signup date |
| `kyc_tier` | TEXT | NOT NULL | Standardized KYC tier |

### 2.2 `dim_merchants`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `merchant_id` | TEXT | PRIMARY KEY | Cleaned merchant identifier |
| `merchant_name` | TEXT | NOT NULL | Merchant trading name |
| `category` | TEXT | NOT NULL | Merchant category code |
| `country` | TEXT | NOT NULL | Country code |
| `risk_tier` | TEXT | NOT NULL | Risk category |
| `onboarded_date` | TEXT | NOT NULL | Onboarding date |
| `avg_ticket_minor` | INTEGER | NOT NULL | Average ticket in paise |

### 2.3 `dim_devices`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `device_id` | TEXT | PRIMARY KEY | Cleaned device identifier |
| `first_seen` | TEXT | NOT NULL | First seen timestamp |
| `distinct_customers_30d` | INTEGER | NOT NULL | Distinct customers in 30 days |
| `distinct_cards_30d` | INTEGER | NOT NULL | Distinct cards in 30 days |
| `txn_count_30d` | INTEGER | NOT NULL | Total transaction volume in 30 days |
| `failed_ratio_30d` | REAL | NOT NULL | Failure ratio |
| `os` | TEXT | NOT NULL | Device OS |
| `country` | TEXT | NOT NULL | Country code |

### 2.4 `stg_events`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `event_id` | TEXT | PRIMARY KEY | Cleaned unique event ID |
| `payment_id` | TEXT | NOT NULL, INDEXED | Associated payment ID |
| `event_type` | TEXT | NOT NULL | Standardized event type (`AUTH`, `CAPTURE`, `VOID`, `FAIL`) |
| `attempt_no` | INTEGER | NOT NULL | Attempt sequence number |
| `event_ts` | TEXT | NOT NULL | ISO UTC timestamp (`YYYY-MM-DD HH:MM:SS`) |
| `customer_id` | TEXT | NOT NULL | Customer identifier |
| `merchant_id` | TEXT | NOT NULL | Merchant identifier |
| `amount_minor` | INTEGER | NOT NULL | Event amount in paise |
| `idempotency_key` | TEXT | NOT NULL | Cleaned idempotency token |
| `device_id` | TEXT | NULLABLE | Device identifier |
| `payment_method` | TEXT | NOT NULL | Payment instrument |
| `channel` | TEXT | NOT NULL | Origination channel |
| `source_system` | TEXT | NOT NULL | Reporting source system |

### 2.5 `events_dropped`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `event_id` | TEXT | NOT NULL | Identifier of the dropped duplicate event |
| `payment_id` | TEXT | NOT NULL | Payment identifier |
| `drop_reason` | TEXT | NOT NULL | Reason for drop (`EXACT_DUPLICATE` or `IDEMPOTENT_REDELIVERY`) |
| `kept_event_id` | TEXT | NOT NULL | Event ID of the retained canonical event |

### 2.6 `stg_refunds`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `refund_id` | TEXT | PRIMARY KEY | Unique refund ID |
| `payment_id` | TEXT | NOT NULL, INDEXED | Referenced payment ID |
| `refund_ts` | TEXT | NOT NULL | ISO UTC timestamp |
| `refund_amount_minor` | INTEGER | NOT NULL | Refund amount in paise |
| `reason_code` | TEXT | NOT NULL | Standardized reason code |
| `refund_status` | TEXT | NOT NULL | Status (`PENDING`, `COMPLETED`, `FAILED`) |
| `initiated_by` | TEXT | NOT NULL | Initiator role |

### 2.7 `stg_status`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `payment_id` | TEXT | PRIMARY KEY | Payment identifier |
| `reported_status` | TEXT | NOT NULL | Downstream reported status |
| `status_ts` | TEXT | NOT NULL | Timestamp of status report |
| `settled_minor` | INTEGER | NULLABLE | Downstream settled amount in paise |

### 2.8 `dq_log`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Log entry identifier |
| `step` | TEXT | NOT NULL | Cleaning pipeline phase |
| `rule` | TEXT | NOT NULL | Rule code applied |
| `entity` | TEXT | NOT NULL | Target table / file name |
| `record_key` | TEXT | NOT NULL | Primary key of subject record |
| `action` | TEXT | NOT NULL | Action executed (`STANDARDIZED`, `DROPPED`, `REJECTED`, `IMPUTED`) |
| `detail` | TEXT | NOT NULL | Detailed description of the operation |

### 2.9 `orphans`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `source` | TEXT | NOT NULL | Source table (`refunds` or `payment_status`) |
| `record_key` | TEXT | NOT NULL | Primary key of orphan record |
| `payment_id` | TEXT | NOT NULL | Referenced payment_id not found in events |
| `detail` | TEXT | NOT NULL | Error context |

### 2.10 `ledger`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `payment_id` | TEXT | PRIMARY KEY | Authoritative unique payment ID |
| `customer_id` | TEXT | NOT NULL, INDEXED | Customer ID |
| `merchant_id` | TEXT | NOT NULL, INDEXED | Merchant ID |
| `device_id` | TEXT | NULLABLE, INDEXED | Device ID |
| `payment_method` | TEXT | NOT NULL | Payment instrument |
| `channel` | TEXT | NOT NULL | Channel |
| `first_event_ts` | TEXT | NOT NULL | First lifecycle event timestamp |
| `last_event_ts` | TEXT | NOT NULL | Final lifecycle event timestamp |
| `attempt_count` | INTEGER | NOT NULL | Maximum attempt sequence number |
| `fail_count` | INTEGER | NOT NULL | Count of FAIL events |
| `capture_count` | INTEGER | NOT NULL | Count of CAPTURE events |
| `authorized_minor` | INTEGER | NOT NULL | Earliest AUTH amount in paise |
| `captured_minor` | INTEGER | NOT NULL | First CAPTURE amount in paise |
| `extra_capture_minor` | INTEGER | NOT NULL | Sum of subsequent CAPTURE amounts in paise |
| `refunded_minor` | INTEGER | NOT NULL | Sum of COMPLETED refund amounts in paise |
| `pending_refund_minor` | INTEGER | NOT NULL | Sum of PENDING refund amounts in paise |
| `net_minor` | INTEGER | NOT NULL | `captured_minor - refunded_minor` in paise |
| `expected_state` | TEXT | NOT NULL | Derived lifecycle state |
| `reported_status` | TEXT | NULLABLE | Downstream reported status |
| `settled_minor` | INTEGER | NULLABLE | Downstream settled amount in paise |
| `status_mismatch` | INTEGER | NOT NULL | 1 if reported status conflicts with expected state |
| `status_missing` | INTEGER | NOT NULL | 1 if payment exists in events but lacks status record |
| `settled_mismatch` | INTEGER | NOT NULL | 1 if settled amount differs from captured by > ₹1 |
| `over_refund_minor` | INTEGER | NOT NULL | `max(0, refunded_minor - captured_minor)` in paise |
| `refund_without_capture_minor` | INTEGER | NOT NULL | `refunded_minor` when `captured_minor == 0` |
| `is_retry_success` | INTEGER | NOT NULL | 1 if initial failure was followed by successful capture |
| `recon_flags` | TEXT | NOT NULL | Comma-separated list of reconciliation flags |

### 2.11 `findings`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Finding ID |
| `payment_id` | TEXT | NOT NULL, INDEXED | Subject payment ID |
| `rule_id` | TEXT | NOT NULL | Rule code (`R01` to `R13`) |
| `rule_name` | TEXT | NOT NULL | Friendly rule identifier |
| `points` | INTEGER | NOT NULL | Risk score weight assigned |
| `exposure_minor` | INTEGER | NOT NULL | Direct financial exposure in paise |
| `evidence_json` | TEXT | NOT NULL | JSON dictionary of supporting values |
| `explanation` | TEXT | NOT NULL | Human-readable analytical narrative |

### 2.12 `review_decisions`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Audit sequence ID |
| `payment_id` | TEXT | NOT NULL, INDEXED | Triaged payment ID |
| `decision` | TEXT | NOT NULL | Reviewer finding (`CONFIRMED_ISSUE`, `FALSE_POSITIVE`, `NEEDS_ESCALATION`, `NEEDS_MORE_INFO`) |
| `reviewer` | TEXT | NOT NULL | Reviewer username / identifier |
| `note` | TEXT | NOT NULL | Reviewer notes and rationale |
| `decided_at` | TEXT | NOT NULL | UTC timestamp of decision |

### 2.13 `pipeline_runs`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `run_id` | TEXT | PRIMARY KEY | Unique run UUID |
| `seed` | INTEGER | NOT NULL | Random seed used |
| `started_at` | TEXT | NOT NULL | Run start timestamp |
| `finished_at` | TEXT | NOT NULL | Run completion timestamp |
| `raw_rows_json` | TEXT | NOT NULL | JSON map of raw ingestion row counts |
| `kept_rows_json` | TEXT | NOT NULL | JSON map of kept staging row counts |

---

## 3. Database Views

### 3.1 `review_queue`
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
