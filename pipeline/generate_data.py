"""
Synthetic data generator for transactions, customers, merchants, devices, and anomalies.

Reads: config.py settings (seed, date window, volume targets, thresholds).
Returns: Generates raw CSV files in data/raw/ and anomaly_truth.csv.
"""

import csv
from datetime import datetime, timedelta
import random
from pathlib import Path
from typing import Dict, List, Any, Set
import numpy as np

import config

INDIAN_CITIES = [
    "Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Ahmedabad",
    "Chennai", "Kolkata", "Surat", "Pune", "Jaipur",
    "Lucknow", "Kanpur", "Nagpur", "Indore", "Thane",
    "Bhopal", "Visakhapatnam", "Pimpri-Chinchwad", "Patna", "Vadodara"
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan", "Krishna", "Ishaan",
    "Shaurya", "Atharv", "Advik", "Pranav", "Kabir", "Ananya", "Diya", "Saanvi", "Aadhya", "Kiara",
    "Pari", "Isha", "Anushka", "Riya", "Navya", "Aditi", "Meera", "Myra", "Ahana", "Tanvi",
    "Rahul", "Rohan", "Pooja", "Priya", "Amit", "Sneha", "Vikram", "Deepak", "Neha", "Sunita"
]

LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Mehta", "Shah", "Reddy", "Nair", "Iyer", "Rao", "Joshi",
    "Deshmukh", "Kulkarni", "Gupta", "Agarwal", "Bose", "Chatterjee", "Banerjee", "Singh", "Kumar", "Chopra"
]

MERCHANT_NAMES_BY_CAT = {
    "GROCERY": ["FreshBazaar", "DailyMart", "QuickSuper", "GreenGrocers"],
    "ELECTRONICS": ["ApexTech", "CircuitWorld", "GadgetZone", "ElectroHub"],
    "TRAVEL": ["SkyWings Travels", "RailFast Bookings", "GoTour Holidays"],
    "FOOD_DELIVERY": ["SpeedyBites", "UrbanCrave", "TiffinExpress"],
    "FASHION": ["TrendVogue", "UrbanStitch", "FabAttire"],
    "GAMING": ["PixelArena", "LevelUp Games", "GameHaven"],
    "UTILITIES": ["PowerPay", "CityGas Utility", "AquaBills"],
    "EDUCATION": ["LearnSphere Academy", "SkillUp Institute", "EduPro Labs"],
}


def _format_money_raw(rupees: float, rng: random.Random) -> str:
    """Format rupee amount into decimal text, with occasional commas or currency symbol noise."""
    r = rng.random()
    if r < 0.05:
        return f"{rupees:,.2f}"
    elif r < 0.08:
        return f"₹{rupees:.2f}"
    elif r < 0.10:
        return f"₹{rupees:,.2f}"
    else:
        return f"{rupees:.2f}"


def _format_ts_raw(dt: datetime, rng: random.Random) -> str:
    """Format datetime with occasional mixed format noise."""
    r = rng.random()
    if r < 0.15:
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    elif r < 0.30:
        return dt.strftime("%d/%m/%Y %H:%M")
    else:
        return dt.strftime("%Y-%m-%d %H:%M:%S")


def _add_id_noise(identifier: str, rng: random.Random) -> str:
    """Occasionally add whitespace or mixed case to an ID."""
    if rng.random() < 0.03:
        prefix = " " if rng.random() < 0.5 else ""
        suffix = " " if rng.random() < 0.5 else " "
        val = identifier.lower() if rng.random() < 0.5 else identifier
        return f"{prefix}{val}{suffix}"
    return identifier


def generate_all_data(seed: int = config.SEED_DEFAULT, output_dir: Any = None) -> Dict[str, int]:
    """
    Generate synthetic raw datasets with routine patterns, injected anomalies, and noise.
    
    Reads: seed and configuration.
    Returns: Dictionary of generated row counts.
    """
    # shortcut: In-memory list aggregation before CSV export, upgrade to chunked streaming for >500k payments
    if output_dir is None:
        output_dir = config.RAW_DIR
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    start_dt = datetime.strptime(config.DATA_START, "%Y-%m-%d %H:%M:%S")
    end_dt = datetime.strptime(config.DATA_END, "%Y-%m-%d %H:%M:%S")
    total_seconds = int((end_dt - start_dt).total_seconds())

    def random_dt(start_sec: int = 0, end_sec: int = total_seconds) -> datetime:
        sec = rng.randint(start_sec, end_sec)
        return start_dt + timedelta(seconds=sec)

    # 1. Customers (300)
    customers = []
    customer_ids = [f"CUST_{i+1:04d}" for i in range(config.TARGET_CUSTOMERS)]
    for cid in customer_ids:
        fn = rng.choice(FIRST_NAMES)
        ln = rng.choice(LAST_NAMES)
        city = rng.choice(INDIAN_CITIES)
        signup_offset_days = rng.randint(30, 800)
        signup_d = (start_dt - timedelta(days=signup_offset_days)).strftime("%Y-%m-%d")
        kyc = rng.choices(config.CUSTOMER_KYC_TIERS, weights=[0.2, 0.5, 0.3])[0]
        customers.append({
            "customer_id": cid,
            "full_name": f"{fn} {ln}",
            "country": "IN",
            "home_city": city,
            "signup_date": signup_d,
            "kyc_tier": kyc,
        })

    # 2. Merchants (25)
    merchants = []
    merchant_ids = [f"MERCH_{i+1:03d}" for i in range(config.TARGET_MERCHANTS)]
    cat_keys = list(MERCHANT_NAMES_BY_CAT.keys())
    merchant_avg_tickets = {}

    for i, mid in enumerate(merchant_ids):
        cat = cat_keys[i % len(cat_keys)]
        name_pool = MERCHANT_NAMES_BY_CAT[cat]
        name = name_pool[(i // len(cat_keys)) % len(name_pool)] + f" {i+1}"
        risk = rng.choices(config.MERCHANT_RISK_TIERS, weights=[0.6, 0.3, 0.1])[0]
        onboard_offset = rng.randint(60, 1000)
        onboard_d = (start_dt - timedelta(days=onboard_offset)).strftime("%Y-%m-%d")
        
        base_ticket = {
            "GROCERY": 850.0,
            "ELECTRONICS": 6500.0,
            "TRAVEL": 4800.0,
            "FOOD_DELIVERY": 450.0,
            "FASHION": 1850.0,
            "GAMING": 750.0,
            "UTILITIES": 1200.0,
            "EDUCATION": 3200.0
        }[cat] * rng.uniform(0.8, 1.25)
        
        merchant_avg_tickets[mid] = base_ticket
        merchants.append({
            "merchant_id": mid,
            "merchant_name": name,
            "category": cat,
            "country": "IN",
            "risk_tier": risk,
            "onboarded_date": onboard_d,
            "avg_ticket_rupees": _format_money_raw(base_ticket, rng)
        })

    # 3. Devices (400)
    devices = []
    device_ids = [f"DEV_{i+1:04d}" for i in range(config.TARGET_DEVICES)]
    os_options = ["Android", "iOS", "Windows", "macOS"]
    for did in device_ids:
        first_dt = start_dt - timedelta(days=rng.randint(10, 300))
        devices.append({
            "device_id": did,
            "first_seen": first_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "distinct_customers_30d": 1,
            "distinct_cards_30d": 1,
            "txn_count_30d": 5,
            "failed_ratio_30d": round(rng.uniform(0.01, 0.08), 3),
            "os": rng.choices(os_options, weights=[0.6, 0.25, 0.1, 0.05])[0],
            "country": "IN"
        })
    device_dict = {d["device_id"]: d for d in devices}

    # 4. Plan Payments (~5,000) & Injected Anomalies
    total_payments = 5000
    payment_ids = [f"PAY_{i+1:06d}" for i in range(total_payments)]
    
    truth_records: List[Dict[str, str]] = []

    spike_merchants = [merchant_ids[2], merchant_ids[6]]
    
    shared_device_ids = device_ids[:15]
    for did in shared_device_ids:
        device_dict[did]["distinct_customers_30d"] = rng.randint(6, 12)
        device_dict[did]["txn_count_30d"] = rng.randint(25, 60)

    refund_velocity_cids = customer_ids[10:16]

    cur_idx = 0
    def take_payments(n: int) -> List[str]:
        nonlocal cur_idx
        res = payment_ids[cur_idx:cur_idx + n]
        cur_idx += n
        return res

    dup_capture_pids = set(take_payments(40))
    for pid in dup_capture_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "DUPLICATE_CAPTURE"})

    over_refund_pids = set(take_payments(30))
    for pid in over_refund_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "OVER_REFUND"})

    refund_no_capture_pids = set(take_payments(25))
    for pid in refund_no_capture_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "REFUND_NO_CAPTURE"})

    status_mismatch_pids = set(take_payments(35))
    for pid in status_mismatch_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "STATUS_MISMATCH"})

    settled_mismatch_pids = set(take_payments(20))
    for pid in settled_mismatch_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "SETTLED_AMOUNT_MISMATCH"})

    double_charge_pairs = []
    dc_pids_raw = take_payments(40)
    for i in range(0, 40, 2):
        double_charge_pairs.append((dc_pids_raw[i], dc_pids_raw[i+1]))
        truth_records.append({"payment_id": dc_pids_raw[i], "anomaly_type": "DOUBLE_CHARGE_PAIR"})
        truth_records.append({"payment_id": dc_pids_raw[i+1], "anomaly_type": "DOUBLE_CHARGE_PAIR"})
    double_charge_all_pids = set(dc_pids_raw)

    retry_storm_pids = set(take_payments(12))
    for pid in retry_storm_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "RETRY_STORM"})

    amount_outlier_pids = set(take_payments(25))
    for pid in amount_outlier_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "AMOUNT_OUTLIER"})

    stuck_auth_pids = set(take_payments(20))
    for pid in stuck_auth_pids:
        truth_records.append({"payment_id": pid, "anomaly_type": "STUCK_AUTH"})

    routine_pids = payment_ids[cur_idx:]
    r_idx = 0
    retry_success_pids = set(routine_pids[r_idx:r_idx + 600])
    r_idx += 600
    partial_refund_pids = set(routine_pids[r_idx:r_idx + 400])
    r_idx += 400
    full_refund_pids = set(routine_pids[r_idx:r_idx + 120])
    r_idx += 120
    failed_only_pids = set(routine_pids[r_idx:r_idx + 300])
    r_idx += 300
    voided_pids = set(routine_pids[r_idx:r_idx + 100])
    r_idx += 100
    clean_settled_pids = set(routine_pids[r_idx:])

    events_raw: List[Dict[str, Any]] = []
    refunds_raw: List[Dict[str, Any]] = []
    status_raw: List[Dict[str, Any]] = []

    evt_counter = 1
    ref_counter = 1
    device_customers_map: Dict[str, Set[str]] = {did: set() for did in device_ids}

    for pid in payment_ids:
        if rng.random() < 0.08:
            did = rng.choice(shared_device_ids)
            cid = rng.choice(customer_ids[:100])
        else:
            did = rng.choice(device_ids[15:])
            cid = rng.choice(customer_ids)

        device_customers_map[did].add(cid)

        if rng.random() < 0.12:
            mid = rng.choice(spike_merchants)
        else:
            mid = rng.choice(merchant_ids)

        avg_ticket = merchant_avg_tickets[mid]
        base_rupees = max(10.0, float(np_rng.lognormal(mean=np.log(avg_ticket), sigma=0.4)))
        base_rupees = round(base_rupees, 2)

        method = rng.choices(config.PAYMENT_METHODS, weights=[0.45, 0.35, 0.12, 0.08])[0]
        channel = rng.choices(config.CHANNELS, weights=[0.4, 0.5, 0.1])[0]
        source_sys = rng.choices(config.SOURCE_SYSTEMS, weights=[0.7, 0.2, 0.1])[0]
        idem_key = f"IDEM_{rng.randint(1000000, 9999999)}"

        t0 = random_dt(0, total_seconds - 3600 * 24 * 4)

        if pid in dup_capture_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid3 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=rng.randint(30, 90)), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid3, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=rng.randint(120, 300)), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "SETTLED",
                "status_ts": t0 + timedelta(minutes=5), "settled_amount": base_rupees
            })

        elif pid in over_refund_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=45), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            refund_amt = round(base_rupees * rng.uniform(1.2, 1.5), 2)
            rid = f"REF_{ref_counter:06d}"; ref_counter += 1
            refunds_raw.append({
                "refund_id": rid, "payment_id": pid, "refund_ts": t0 + timedelta(days=rng.randint(1, 4)),
                "refund_amount": refund_amt, "reason_code": "CUSTOMER_REQUEST",
                "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "REFUNDED",
                "status_ts": t0 + timedelta(days=5), "settled_amount": base_rupees
            })

        elif pid in refund_no_capture_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "FAIL", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            rid = f"REF_{ref_counter:06d}"; ref_counter += 1
            refunds_raw.append({
                "refund_id": rid, "payment_id": pid, "refund_ts": t0 + timedelta(hours=rng.randint(2, 24)),
                "refund_amount": base_rupees, "reason_code": "FRAUD_CLAIM",
                "refund_status": "COMPLETED", "initiated_by": "SUPPORT"
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "FAILED",
                "status_ts": t0 + timedelta(minutes=5), "settled_amount": 0.0
            })

        elif pid in status_mismatch_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "FAIL", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "SETTLED",
                "status_ts": t0 + timedelta(minutes=2), "settled_amount": base_rupees
            })

        elif pid in settled_mismatch_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=30), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            diff = round(rng.uniform(5.0, 50.0), 2)
            settled_val = max(1.0, base_rupees - diff if rng.random() < 0.5 else base_rupees + diff)
            status_raw.append({
                "payment_id": pid, "reported_status": "SETTLED",
                "status_ts": t0 + timedelta(minutes=5), "settled_amount": settled_val
            })

        elif pid in retry_storm_pids:
            num_attempts = rng.randint(4, 7)
            t_curr = t0
            for att in range(1, num_attempts + 1):
                eid = f"EVT_{evt_counter:07d}"; evt_counter += 1
                ev_type = "FAIL" if att < num_attempts else "AUTH"
                events_raw.append({
                    "event_id": eid, "payment_id": pid, "event_type": ev_type, "attempt_no": att,
                    "event_ts": t_curr, "customer_id": cid, "merchant_id": mid,
                    "amount": base_rupees, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
                    "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
                })
                t_curr += timedelta(seconds=rng.randint(30, 90))
            status_raw.append({
                "payment_id": pid, "reported_status": "FAILED",
                "status_ts": t_curr + timedelta(minutes=1), "settled_amount": 0.0
            })

        elif pid in amount_outlier_pids:
            outlier_rupees = round(avg_ticket * rng.uniform(10.0, 16.0), 2)
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": outlier_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=40), "customer_id": cid, "merchant_id": mid,
                "amount": outlier_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "SETTLED",
                "status_ts": t0 + timedelta(minutes=5), "settled_amount": outlier_rupees
            })

        elif pid in stuck_auth_pids:
            stuck_t0 = end_dt - timedelta(days=rng.randint(4, 15), hours=rng.randint(1, 12))
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": stuck_t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "PENDING",
                "status_ts": stuck_t0 + timedelta(minutes=1), "settled_amount": 0.0
            })

        elif pid in failed_only_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "FAIL", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "FAILED",
                "status_ts": t0 + timedelta(minutes=1), "settled_amount": 0.0
            })

        elif pid in voided_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "VOID", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=120), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "VOIDED",
                "status_ts": t0 + timedelta(minutes=3), "settled_amount": 0.0
            })

        elif pid in retry_success_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid3 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "FAIL", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            t1 = t0 + timedelta(seconds=rng.randint(20, 60))
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "AUTH", "attempt_no": 2,
                "event_ts": t1, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid3, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 2,
                "event_ts": t1 + timedelta(seconds=25), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "SETTLED",
                "status_ts": t1 + timedelta(minutes=2), "settled_amount": base_rupees
            })

        elif pid in partial_refund_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=40), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            part_rupees = round(base_rupees * rng.uniform(0.3, 0.7), 2)
            rid = f"REF_{ref_counter:06d}"; ref_counter += 1
            refunds_raw.append({
                "refund_id": rid, "payment_id": pid, "refund_ts": t0 + timedelta(days=rng.randint(1, 5)),
                "refund_amount": part_rupees, "reason_code": "CUSTOMER_REQUEST",
                "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "PARTIALLY_REFUNDED",
                "status_ts": t0 + timedelta(days=6), "settled_amount": base_rupees
            })

        elif pid in full_refund_pids:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=40), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            rid = f"REF_{ref_counter:06d}"; ref_counter += 1
            refunds_raw.append({
                "refund_id": rid, "payment_id": pid, "refund_ts": t0 + timedelta(days=rng.randint(1, 5)),
                "refund_amount": base_rupees, "reason_code": "DEFECTIVE",
                "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "REFUNDED",
                "status_ts": t0 + timedelta(days=6), "settled_amount": base_rupees
            })

        elif pid in double_charge_all_pids:
            pass

        else:
            eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
            events_raw.append({
                "event_id": eid1, "payment_id": pid, "event_type": "AUTH", "attempt_no": 1,
                "event_ts": t0, "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            events_raw.append({
                "event_id": eid2, "payment_id": pid, "event_type": "CAPTURE", "attempt_no": 1,
                "event_ts": t0 + timedelta(seconds=35), "customer_id": cid, "merchant_id": mid,
                "amount": base_rupees, "currency": "INR", "idempotency_key": idem_key,
                "device_id": did, "payment_method": method, "channel": channel, "source_system": source_sys
            })
            status_raw.append({
                "payment_id": pid, "reported_status": "SETTLED",
                "status_ts": t0 + timedelta(minutes=5), "settled_amount": base_rupees
            })

    # Double charge pairs (40 payments = 20 pairs)
    for p1, p2 in double_charge_pairs:
        pair_cid = rng.choice(customer_ids)
        pair_mid = rng.choice(merchant_ids)
        pair_amt = round(merchant_avg_tickets[pair_mid] * rng.uniform(0.9, 1.2), 2)
        pair_t0 = random_dt(0, total_seconds - 3600 * 24 * 5)
        
        eid1 = f"EVT_{evt_counter:07d}"; evt_counter += 1
        eid2 = f"EVT_{evt_counter:07d}"; evt_counter += 1
        events_raw.append({
            "event_id": eid1, "payment_id": p1, "event_type": "AUTH", "attempt_no": 1,
            "event_ts": pair_t0, "customer_id": pair_cid, "merchant_id": pair_mid,
            "amount": pair_amt, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
            "device_id": rng.choice(device_ids), "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        })
        events_raw.append({
            "event_id": eid2, "payment_id": p1, "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": pair_t0 + timedelta(seconds=20), "customer_id": pair_cid, "merchant_id": pair_mid,
            "amount": pair_amt, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
            "device_id": rng.choice(device_ids), "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        })
        status_raw.append({
            "payment_id": p1, "reported_status": "SETTLED",
            "status_ts": pair_t0 + timedelta(minutes=2), "settled_amount": pair_amt
        })
        
        pair_t1 = pair_t0 + timedelta(seconds=rng.randint(60, 240))
        eid3 = f"EVT_{evt_counter:07d}"; evt_counter += 1
        eid4 = f"EVT_{evt_counter:07d}"; evt_counter += 1
        events_raw.append({
            "event_id": eid3, "payment_id": p2, "event_type": "AUTH", "attempt_no": 1,
            "event_ts": pair_t1, "customer_id": pair_cid, "merchant_id": pair_mid,
            "amount": pair_amt, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
            "device_id": rng.choice(device_ids), "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        })
        events_raw.append({
            "event_id": eid4, "payment_id": p2, "event_type": "CAPTURE", "attempt_no": 1,
            "event_ts": pair_t1 + timedelta(seconds=25), "customer_id": pair_cid, "merchant_id": pair_mid,
            "amount": pair_amt, "currency": "INR", "idempotency_key": f"IDEM_{rng.randint(1000000, 9999999)}",
            "device_id": rng.choice(device_ids), "payment_method": "CARD", "channel": "WEB", "source_system": "GATEWAY"
        })
        status_raw.append({
            "payment_id": p2, "reported_status": "SETTLED",
            "status_ts": pair_t1 + timedelta(minutes=2), "settled_amount": pair_amt
        })

    # Refund velocity for 6 customers
    for v_cid in refund_velocity_cids:
        cand_pids = [
            ev["payment_id"] for ev in events_raw
            if ev["event_type"] == "CAPTURE" and ev["payment_id"] in clean_settled_pids
        ]
        chosen = cand_pids[:3]
        clean_settled_pids.difference_update(chosen)
        win_start = random_dt(0, total_seconds - 3600 * 24 * 3)
        for i, p_ch in enumerate(chosen):
            for ev in events_raw:
                if ev["payment_id"] == p_ch:
                    ev["customer_id"] = v_cid
            r_ts = win_start + timedelta(hours=i * 5 + 1)
            rid = f"REF_{ref_counter:06d}"; ref_counter += 1
            refunds_raw.append({
                "refund_id": rid, "payment_id": p_ch, "refund_ts": r_ts,
                "refund_amount": 500.0, "reason_code": "CUSTOMER_REQUEST",
                "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"
            })
            truth_records.append({"payment_id": p_ch, "anomaly_type": "REFUND_VELOCITY"})

    # Merchant refund spike for 2 merchants
    for smid in spike_merchants:
        sm_captures = [
            ev["payment_id"] for ev in events_raw
            if ev["merchant_id"] == smid and ev["event_type"] == "CAPTURE"
        ]
        num_refund = max(18, int(len(sm_captures) * 0.4))
        for p_sm in sm_captures[:num_refund]:
            rid = f"REF_{ref_counter:06d}"; ref_counter += 1
            refunds_raw.append({
                "refund_id": rid, "payment_id": p_sm,
                "refund_ts": random_dt(total_seconds // 2, total_seconds - 3600),
                "refund_amount": 800.0, "reason_code": "DEFECTIVE",
                "refund_status": "COMPLETED", "initiated_by": "CUSTOMER"
            })
            truth_records.append({"payment_id": p_sm, "anomaly_type": "MERCHANT_REFUND_SPIKE"})

    # List payments on shared devices in truth
    for ev in events_raw:
        if ev.get("device_id") in shared_device_ids:
            truth_records.append({"payment_id": ev["payment_id"], "anomaly_type": "SHARED_DEVICE"})

    # Routine failed / pending refunds (~60)
    settled_for_fail_ref = [
        ev["payment_id"] for ev in events_raw
        if ev["event_type"] == "CAPTURE" and ev["payment_id"] in clean_settled_pids
    ][:60]
    for p_fr in settled_for_fail_ref:
        rid = f"REF_{ref_counter:06d}"; ref_counter += 1
        st = "FAILED" if rng.random() < 0.6 else "PENDING"
        refunds_raw.append({
            "refund_id": rid, "payment_id": p_fr,
            "refund_ts": random_dt(total_seconds // 2, total_seconds - 3600),
            "refund_amount": 250.0, "reason_code": "CUSTOMER_REQUEST",
            "refund_status": st, "initiated_by": "CUSTOMER"
        })

    # L1 exact duplicates (~250)
    sample_for_l1 = rng.sample(events_raw, min(250, len(events_raw)))
    for ev in sample_for_l1:
        events_raw.append(dict(ev))

    # L2 idempotent re-deliveries (~300)
    sample_for_l2 = rng.sample(events_raw, min(300, len(events_raw)))
    for ev in sample_for_l2:
        copy_ev = dict(ev)
        copy_ev["event_id"] = f"EVT_{evt_counter:07d}"; evt_counter += 1
        copy_ev["event_ts"] = ev["event_ts"] + timedelta(minutes=rng.randint(5, 120))
        events_raw.append(copy_ev)

    # Inject Noise (Section 4.6)
    neg_zero_events = rng.sample(events_raw, 5)
    for idx, ev in enumerate(neg_zero_events):
        ev["amount"] = -100.0 if idx % 2 == 0 else 0.0

    bad_ts_events = rng.sample(events_raw, 5)
    for ev in bad_ts_events:
        ev["event_ts"] = "N/A"

    for i in range(10):
        orph_pid = f"ORPH_PAY_{i+1:04d}"
        rid = f"REF_{ref_counter:06d}"; ref_counter += 1
        refunds_raw.append({
            "refund_id": rid, "payment_id": orph_pid,
            "refund_ts": random_dt(), "refund_amount": 500.0,
            "reason_code": "CUSTOMER_REQUEST", "refund_status": "COMPLETED",
            "initiated_by": "CUSTOMER"
        })
        truth_records.append({"payment_id": orph_pid, "anomaly_type": "ORPHAN_REFUND"})

    for i in range(10):
        orph_pid = f"ORPH_STAT_PAY_{i+1:04d}"
        status_raw.append({
            "payment_id": orph_pid, "reported_status": "SETTLED",
            "status_ts": random_dt(), "settled_amount": 1000.0
        })

    # Write files
    with open(output_dir / "customers.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["customer_id", "full_name", "country", "home_city", "signup_date", "kyc_tier"])
        writer.writeheader()
        for c in customers:
            writer.writerow({
                "customer_id": _add_id_noise(c["customer_id"], rng),
                "full_name": c["full_name"],
                "country": c["country"],
                "home_city": c["home_city"],
                "signup_date": c["signup_date"],
                "kyc_tier": c["kyc_tier"]
            })

    with open(output_dir / "merchants.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["merchant_id", "merchant_name", "category", "country", "risk_tier", "onboarded_date", "avg_ticket_rupees"])
        writer.writeheader()
        for m in merchants:
            writer.writerow({
                "merchant_id": _add_id_noise(m["merchant_id"], rng),
                "merchant_name": m["merchant_name"],
                "category": m["category"],
                "country": m["country"],
                "risk_tier": m["risk_tier"],
                "onboarded_date": m["onboarded_date"],
                "avg_ticket_rupees": m["avg_ticket_rupees"]
            })

    with open(output_dir / "device_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["device_id", "first_seen", "distinct_customers_30d", "distinct_cards_30d", "txn_count_30d", "failed_ratio_30d", "os", "country"])
        writer.writeheader()
        for d in devices:
            writer.writerow({
                "device_id": _add_id_noise(d["device_id"], rng),
                "first_seen": d["first_seen"],
                "distinct_customers_30d": d["distinct_customers_30d"],
                "distinct_cards_30d": d["distinct_cards_30d"],
                "txn_count_30d": d["txn_count_30d"],
                "failed_ratio_30d": d["failed_ratio_30d"],
                "os": d["os"],
                "country": d["country"]
            })

    with open(output_dir / "transactions.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "event_id", "payment_id", "event_type", "attempt_no", "event_ts",
            "customer_id", "merchant_id", "amount", "currency", "idempotency_key",
            "device_id", "payment_method", "channel", "source_system"
        ])
        writer.writeheader()
        for ev in events_raw:
            ts_str = ev["event_ts"] if isinstance(ev["event_ts"], str) else _format_ts_raw(ev["event_ts"], rng)
            amt_str = ev["amount"] if isinstance(ev["amount"], str) else _format_money_raw(ev["amount"], rng)
            
            curr_str = ev["currency"]
            if rng.random() < 0.04:
                curr_str = "inr" if rng.random() < 0.5 else " INR"

            mid_val = "" if rng.random() < 0.01 else _add_id_noise(ev["merchant_id"], rng)
            did_val = "" if rng.random() < 0.03 else _add_id_noise(ev["device_id"], rng)

            writer.writerow({
                "event_id": _add_id_noise(ev["event_id"], rng),
                "payment_id": _add_id_noise(ev["payment_id"], rng),
                "event_type": ev["event_type"],
                "attempt_no": ev["attempt_no"],
                "event_ts": ts_str,
                "customer_id": _add_id_noise(ev["customer_id"], rng),
                "merchant_id": mid_val,
                "amount": amt_str,
                "currency": curr_str,
                "idempotency_key": _add_id_noise(ev["idempotency_key"], rng),
                "device_id": did_val,
                "payment_method": ev["payment_method"],
                "channel": ev["channel"],
                "source_system": ev["source_system"]
            })

    with open(output_dir / "refunds.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "refund_id", "payment_id", "refund_ts", "refund_amount", "reason_code", "refund_status", "initiated_by"
        ])
        writer.writeheader()
        for r in refunds_raw:
            ts_str = r["refund_ts"] if isinstance(r["refund_ts"], str) else _format_ts_raw(r["refund_ts"], rng)
            amt_str = r["refund_amount"] if isinstance(r["refund_amount"], str) else _format_money_raw(r["refund_amount"], rng)
            reason = "" if rng.random() < 0.08 else r["reason_code"]
            writer.writerow({
                "refund_id": _add_id_noise(r["refund_id"], rng),
                "payment_id": _add_id_noise(r["payment_id"], rng),
                "refund_ts": ts_str,
                "refund_amount": amt_str,
                "reason_code": reason,
                "refund_status": r["refund_status"],
                "initiated_by": r["initiated_by"]
            })

    with open(output_dir / "payment_status.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["payment_id", "reported_status", "status_ts", "settled_amount"])
        writer.writeheader()
        for s in status_raw:
            ts_str = s["status_ts"] if isinstance(s["status_ts"], str) else _format_ts_raw(s["status_ts"], rng)
            amt_str = s["settled_amount"] if isinstance(s["settled_amount"], str) else _format_money_raw(s["settled_amount"], rng)
            writer.writerow({
                "payment_id": _add_id_noise(s["payment_id"], rng),
                "reported_status": s["reported_status"],
                "status_ts": ts_str,
                "settled_amount": amt_str
            })

    truth_df_rows = []
    seen_truth_pairs = set()
    for t in truth_records:
        pair = (t["payment_id"], t["anomaly_type"])
        if pair not in seen_truth_pairs:
            seen_truth_pairs.add(pair)
            truth_df_rows.append(t)

    with open(output_dir / "anomaly_truth.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["payment_id", "anomaly_type"])
        writer.writeheader()
        for t in truth_df_rows:
            writer.writerow(t)

    counts = {
        "customers": len(customers),
        "merchants": len(merchants),
        "devices": len(devices),
        "events": len(events_raw),
        "refunds": len(refunds_raw),
        "payment_status": len(status_raw),
        "truth_records": len(truth_df_rows)
    }
    return counts
