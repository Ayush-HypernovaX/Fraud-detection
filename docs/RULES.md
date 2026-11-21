# Anomaly Detection Rules Catalogue

Complete specification of all explainable detection rules ($R01$ through $R13$), scoring weights, exposure logic, and concrete worked examples.

---

## Rule Definitions & Point Allocations

| ID | Rule Name | Trigger Condition | Points | Financial Exposure Formula |
|---|---|---|---|---|
| **R01** | `DUPLICATE_CAPTURE` | `capture_count >= 2` after L1/L2 deduplication | 40 | `extra_capture_minor` |
| **R02** | `OVER_REFUND` | `over_refund_minor > 0` | 45 | `over_refund_minor` |
| **R03** | `REFUND_WITHOUT_CAPTURE` | `refund_without_capture_minor > 0` | 40 | `refund_without_capture_minor` |
| **R04** | `STATUS_MISMATCH` | `status_mismatch = 1` | 25 | `captured_minor` (or `authorized_minor` if 0) |
| **R05** | `SETTLED_AMOUNT_MISMATCH` | `settled_mismatch = 1` ($|\text{settled} - \text{captured}| > ₹1$) | 25 | $|\text{settled_minor} - \text{captured_minor}|$ |
| **R06** | `POSSIBLE_DOUBLE_CHARGE` | Two distinct payments, same customer, merchant, and captured amount within 5 min | 30 | `captured_minor` of the later payment |
| **R07** | `RETRY_STORM` | Single payment with $\ge 4$ attempts within 10 minutes | 15 | ₹0 |
| **R08** | `REFUND_VELOCITY` | Customer has $\ge 3$ COMPLETED refunds in any rolling 24-hour window | 20 | Sum of those refund amounts |
| **R09** | `SHARED_DEVICE` | Device used by $\ge 5$ distinct customers within 30 days | 20 | ₹0 |
| **R10** | `AMOUNT_OUTLIER` | Robust z-score of capture amount $> 3.5$ relative to merchant's median/MAD (min 20 captures) | 10 | ₹0 |
| **R11** | `STUCK_AUTH` | Expected state is `STUCK_AUTH` (AUTH $> 3$ days old with no capture/void/fail) | 10 | `authorized_minor` |
| **R12** | `MERCHANT_REFUND_SPIKE` | Merchant refund rate $\ge 3\times$ portfolio median (min 40 captures); applies to that merchant's refunded payments | 10 | ₹0 |
| **R13** | `ORPHAN_REFUND` | Refund record exists for a `payment_id` absent from all cleaned event records | 20 | `refund_amount_minor` |

---

## Detailed Rules & Worked Examples

### R01: DUPLICATE_CAPTURE
- **Condition:** A single payment lifecycle experiences more than one `CAPTURE` event that remains after exact duplicate (L1) and idempotent re-delivery (L2) deduplication.
- **Points:** 40
- **Exposure:** Sum of amounts for all capture events after the first.
- **Worked Example:** `PAY_1001` receives a legitimate capture of ₹1,500.00 at 10:02:11. At 10:04:36, a second capture event arrives with a distinct idempotency key for ₹1,500.00.
  - *Explanation:* `"Payment captured twice (₹1,500.00 at 10:02:11 and 10:04:36) with different idempotency keys. Extra capture of ₹1,500.00 may be an accidental double capture."`

### R02: OVER_REFUND
- **Condition:** Sum of `COMPLETED` refunds exceeds the original captured value (`refunded_minor > captured_minor`).
- **Points:** 45
- **Exposure:** `refunded_minor - captured_minor`
- **Worked Example:** `PAY_1002` captured ₹2,000.00. Two completed refunds of ₹1,500.00 and ₹1,000.00 are recorded, totaling ₹2,500.00.
  - *Explanation:* `"Total refunded amount ₹2,500.00 exceeds captured amount ₹2,000.00 by ₹500.00."`

### R03: REFUND_WITHOUT_CAPTURE
- **Condition:** A `COMPLETED` refund is logged for a payment that never achieved a successful `CAPTURE` (e.g. only `AUTH`, `FAIL`, or `VOID`).
- **Points:** 40
- **Exposure:** Full refund amount.
- **Worked Example:** `PAY_1003` has attempt 1 FAIL. No capture occurred. A refund of ₹800.00 with status `COMPLETED` is recorded.
  - *Explanation:* `"Completed refund of ₹800.00 issued on a payment with no recorded capture (expected state: FAILED)."`

### R04: STATUS_MISMATCH
- **Condition:** Downstream reported status contradicts authoritative reconstructed event lifecycle.
- **Points:** 25
- **Exposure:** `captured_minor` (or `authorized_minor` if uncaptured).
- **Worked Example:** `PAY_1004` only contains `FAIL` events (expected state: `FAILED`), but downstream status table reports `SETTLED`.
  - *Explanation:* `"Downstream status SETTLED contradicts reconstructed lifecycle state FAILED."`

### R05: SETTLED_AMOUNT_MISMATCH
- **Condition:** Expected settled payments have a downstream `settled_amount` differing from captured amount by more than ₹1.00 (100 paise).
- **Points:** 25
- **Exposure:** $|\text{settled} - \text{captured}|$
- **Worked Example:** `PAY_1005` captured ₹3,000.00, but downstream `settled_amount` is reported as ₹2,500.00.
  - *Explanation:* `"Downstream settled amount ₹2,500.00 differs from captured amount ₹3,000.00 by ₹500.00."`

### R06: POSSIBLE_DOUBLE_CHARGE
- **Condition:** Two different `payment_id` values for the same customer, merchant, and captured amount occur within 5 minutes.
- **Points:** 30
- **Exposure:** Captured amount of the subsequent payment.
- **Worked Example:** Customer `CUST_021` buys from `MERCH_04` for ₹1,200.00 under `PAY_201` at 14:00:00. At 14:02:15, `PAY_202` is captured for the same customer, merchant, and amount.
  - *Explanation:* `"Possible double charge: distinct payment PAY_201 for identical amount ₹1,200.00 captured within 2.2 minutes."`

### R07: RETRY_STORM
- **Condition:** 4 or more attempts recorded on a single payment within a 10-minute window.
- **Points:** 15
- **Exposure:** ₹0
- **Worked Example:** `PAY_1007` records 5 payment attempts between 11:00:05 and 11:06:20.
  - *Explanation:* `"High retry storm: 5 attempts recorded within 6.2 minutes."`

### R08: REFUND_VELOCITY
- **Condition:** A customer triggers 3 or more `COMPLETED` refunds within any rolling 24-hour window across their payments.
- **Points:** 20
- **Exposure:** Aggregate sum of those refunds in the window.
- **Worked Example:** Customer `CUST_089` has completed refunds at 09:00, 15:30, and 21:10 on 2026-09-12 totaling ₹4,200.00.
  - *Explanation:* `"Customer CUST_089 initiated 3 completed refunds within 24 hours totaling ₹4,200.00."`

### R09: SHARED_DEVICE
- **Condition:** Device summary and event data indicate the device has been utilized by 5 or more distinct customers within 30 days.
- **Points:** 20
- **Exposure:** ₹0
- **Worked Example:** Device `DEV_0045` was used by 7 distinct customers in the past 30 days.
  - *Explanation:* `"Suspicious device sharing: device DEV_0045 was used by 7 distinct customers within 30 days."`

### R10: AMOUNT_OUTLIER
- **Condition:** Capture amount robust z-score $> 3.5$ relative to that merchant's historical median and MAD:
  $$z = \frac{0.6745 \times (x - \text{median})}{\text{MAD}}$$
  Merchant must have at least 20 captures; skipped if $\text{MAD} = 0$.
- **Points:** 10
- **Exposure:** ₹0
- **Worked Example:** Merchant `MERCH_03` has median capture ₹500.00 and MAD ₹100.00. A capture of ₹4,500.00 yields $z = 26.98$.
  - *Explanation:* `"Capture amount ₹4,500.00 is an extreme outlier (robust z-score 27.0) for merchant MERCH_03."`

### R11: STUCK_AUTH
- **Condition:** Earliest `AUTH` event is older than 3 days relative to window end (`2026-10-31 23:59:59`) with no subsequent capture, void, or failure, while reported as `PENDING`.
- **Points:** 10
- **Exposure:** Authorized amount.
- **Worked Example:** `PAY_1011` authorized ₹1,800.00 on 2026-10-15 and remained in pending state for 16 days.
  - *Explanation:* `"Authorization from 2026-10-15 has remained pending for 16.0 days without capture or cancellation."`

### R12: MERCHANT_REFUND_SPIKE
- **Condition:** Merchant has a value refund rate $\ge 3\times$ the portfolio median refund rate (minimum 40 captured payments). Applied to that merchant's refunded payments.
- **Points:** 10
- **Exposure:** ₹0
- **Worked Example:** Portfolio median refund rate is 2.5%. Merchant `MERCH_09` has a 12.0% refund rate with 65 captures.
  - *Explanation:* `"Merchant MERCH_09 refund rate (12.0%) is 4.8x the portfolio median (2.5%)."`

### R13: ORPHAN_REFUND
- **Condition:** A refund row references a `payment_id` that does not exist in any cleaned event records.
- **Points:** 20
- **Exposure:** Full refund amount.
- **Worked Example:** Refund `REF_9999` for ₹750.00 references `PAY_XXXXX`, which has zero transaction events.
  - *Explanation:* `"Orphan refund of ₹750.00 has no matching transaction lifecycle events."`
