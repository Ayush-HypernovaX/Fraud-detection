"""
Configuration module for Transaction Anomaly & Refund Investigation System.

Reads: None (single source of truth for constants).
Returns: Centralized configuration values, paths, thresholds, and mappings.
"""

from pathlib import Path
from typing import Dict, List, Tuple

# Base paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DB_PATH = PROCESSED_DIR / "payments.db"

# Generator constants
SEED_DEFAULT = 42
DATA_START = "2026-09-01 00:00:00"
DATA_END = "2026-10-31 23:59:59"

# Target generation volumes
TARGET_CUSTOMERS = 300
TARGET_MERCHANTS = 25
TARGET_DEVICES = 400
TARGET_PAYMENTS = 5000

# Cleaning & parsing rules
ALLOWED_TIMESTAMP_FORMATS = [
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M",
]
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
SETTLED_TOLERANCE_MINOR = 100  # 100 paise = 1 INR
MERCHANT_SPIKE_MULTIPLE = 3
MERCHANT_SPIKE_MIN_CAPTURES = 40
QUEUE_DEFAULT_MIN_SCORE = 20

# Scoring points
POINTS: Dict[str, int] = {
    "R01": 40,
    "R02": 45,
    "R03": 40,
    "R04": 25,
    "R05": 25,
    "R06": 30,
    "R07": 15,
    "R08": 20,
    "R09": 20,
    "R10": 10,
    "R11": 20,
    "R12": 10,
    "R13": 20,
}

RULE_NAMES: Dict[str, str] = {
    "R01": "DUPLICATE_CAPTURE",
    "R02": "OVER_REFUND",
    "R03": "REFUND_WITHOUT_CAPTURE",
    "R04": "STATUS_MISMATCH",
    "R05": "SETTLED_AMOUNT_MISMATCH",
    "R06": "POSSIBLE_DOUBLE_CHARGE",
    "R07": "RETRY_STORM",
    "R08": "REFUND_VELOCITY",
    "R09": "SHARED_DEVICE",
    "R10": "AMOUNT_OUTLIER",
    "R11": "STUCK_AUTH",
    "R12": "MERCHANT_REFUND_SPIKE",
    "R13": "ORPHAN_REFUND",
}

RULE_CONDITIONS: Dict[str, str] = {
    "R01": "capture_count >= 2 after L1/L2 dedupe",
    "R02": "over_refund_minor > 0",
    "R03": "refund_without_capture_minor > 0",
    "R04": "status_mismatch = 1",
    "R05": "settled_mismatch = 1 (abs diff > ₹1)",
    "R06": "distinct payments with same customer, merchant, amount captured within 5 min",
    "R07": "4+ attempts within 10 min",
    "R08": "customer has 3+ COMPLETED refunds in rolling 24 h",
    "R09": "device used by 5+ distinct customers in 30 d",
    "R10": "capture amount robust z-score > 3.5 vs merchant",
    "R11": "expected state STUCK_AUTH (AUTH > 3 days with no resolution)",
    "R12": "merchant refund rate >= 3x portfolio median (min 40 captures)",
    "R13": "refund row with no matching payment in events",
}

SEVERITY_BANDS: List[Tuple[str, int]] = [
    ("CRITICAL", 70),
    ("HIGH", 40),
    ("MEDIUM", 20),
    ("LOW", 1),
    ("ROUTINE", 0),
]

# Color map
SEVERITY_COLORS: Dict[str, str] = {
    "CRITICAL": "#991B1B",  # Dark red
    "HIGH": "#EA580C",      # Orange
    "MEDIUM": "#D97706",    # Amber
    "LOW": "#64748B",       # Blue-grey
    "ROUTINE": "#10B981",   # Green
}

THEME_COLORS = {
    "primary": "#1E3A8A",
    "secondary": "#3B82F6",
    "accent": "#0D9488",
    "background": "#F8FAFC",
    "surface": "#FFFFFF",
    "text": "#0F172A",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
}

# Domain vocabularies / enums
CUSTOMER_KYC_TIERS = ["BASIC", "STANDARD", "FULL"]
MERCHANT_CATEGORIES = [
    "GROCERY",
    "ELECTRONICS",
    "TRAVEL",
    "FOOD_DELIVERY",
    "FASHION",
    "GAMING",
    "UTILITIES",
    "EDUCATION",
]
MERCHANT_RISK_TIERS = ["LOW", "MEDIUM", "HIGH"]
EVENT_TYPES = ["AUTH", "CAPTURE", "VOID", "FAIL"]
PAYMENT_METHODS = ["CARD", "UPI", "NETBANKING", "WALLET"]
CHANNELS = ["WEB", "APP", "POS"]
SOURCE_SYSTEMS = ["GATEWAY", "ACQUIRER", "WEBHOOK"]
REFUND_REASONS = [
    "CUSTOMER_REQUEST",
    "DEFECTIVE",
    "NOT_DELIVERED",
    "DUPLICATE_CHARGE",
    "FRAUD_CLAIM",
    "OTHER",
    "UNSPECIFIED",
]
REFUND_STATUSES = ["PENDING", "COMPLETED", "FAILED"]
INITIATED_BY = ["CUSTOMER", "MERCHANT", "SUPPORT"]
REPORTED_STATUSES = [
    "SETTLED",
    "FAILED",
    "VOIDED",
    "PENDING",
    "REFUNDED",
    "PARTIALLY_REFUNDED",
]
DECISION_STATUSES = [
    "CONFIRMED_ISSUE",
    "FALSE_POSITIVE",
    "NEEDS_ESCALATION",
    "NEEDS_MORE_INFO",
]
