"""System-wide configuration, version pins, DPDP rules, and RBAC matrix.

Group 64:
- Navneet Sharma (2025AC05038)
- Neelabh Sharma (2025AC05304)
- Prasanna Venkatesan Gopinathan (2025AC05356)
- Palla Jairam (2025AD05086)
- Nikhil Sharma (2025AC05986)
"""

from pathlib import Path

GROUP_NUMBER = 64
GROUP_MEMBERS = [
    {"name": "Navneet Sharma", "id": "2025AC05038"},
    {"name": "Neelabh Sharma", "id": "2025AC05304"},
    {"name": "Prasanna Venkatesan Gopinathan", "id": "2025AC05356"},
    {"name": "Palla Jairam", "id": "2025AD05086"},
    {"name": "Nikhil Sharma", "id": "2025AC05986"},
]

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
EVENTS_DIR = DATA_DIR / "events"

STORAGE_DIR = BASE_DIR / "storage"
BRONZE_DIR = STORAGE_DIR / "bronze"
SILVER_DIR = STORAGE_DIR / "silver"
QUARANTINE_DIR = STORAGE_DIR / "quarantine"
OLAP_DIR = STORAGE_DIR / "olap"
OLTP_DIR = STORAGE_DIR / "oltp"
VECTOR_DIR = STORAGE_DIR / "vector_store"
VAULT_DIR = STORAGE_DIR / "dpdp_vault"

ARTIFACTS_DIR = BASE_DIR / "artifacts"
DIAGRAMS_DIR = ARTIFACTS_DIR / "diagrams"
LOGS_DIR = ARTIFACTS_DIR / "logs"

# Pipeline & Governance Version Pins (Task 6: Reproducibility & Rollback)
PIPELINE_VERSION = "1.2.0"
DATASET_VERSION = "2026.12.12-v1"
FEATURE_DEF_VERSION = "fs-v2.1.0"
RULESET_VERSION = "plan-rules-v1.4.0"
ACTIVE_JD_VERSIONS = {
    "JD-PLAT-2026-v3": "2026-09-01",
    "JD-STAFF-AI-2026-v2": "2026-10-15",
    "JD-POC-GENAI-2026-v1": "2026-11-20",
}
STALE_JD_CUTOFF_YEAR = 2025

# Quality Gate Thresholds
FEEDBACK_CONFLICT_RATING_HIGH = 4.2
FEEDBACK_CONFLICT_SENTIMENT_MIN = -0.25
MAX_REVIEWER_SCORE_SPREAD = 2.0

# NFR & SLA Targets
SLA_SCHEDULE_RECALC_MS = 500.0
DEFAULT_WEEKLY_CAPACITY_HOURS = 6.0
MIN_WEEKLY_STUDY_HOURS = 1.0

# DPDP Act 2023 Retention & Privacy Controls
DPDP_RETENTION_DAYS = {
    "interview_notes": 180,
    "medical_leave_metadata": 0,  # Never persisted in analytics/plans; masked immediately
    "resumes": 365,
    "training_plans": 730,
    "audit_logs": 1825,
}

# Role-Based Access Control (RBAC) Field Visibility Matrix
# Enforces least-privilege access across personas defined in CONOPS
RBAC_POLICY = {
    "employee": {
        "can_view_raw_interview_notes": False,
        "can_view_promotion_committee_notes": False,
        "can_view_360_raw_attributed": False,
        "can_view_leave_medical_reason": False,
        "can_approve_promotion": False,
        "can_sign_off_rubric": False,
        "can_trigger_schedule_event": True,
    },
    "manager": {
        "can_view_raw_interview_notes": True,
        "can_view_promotion_committee_notes": True,
        "can_view_360_raw_attributed": False,  # Anonymized summary only
        "can_view_leave_medical_reason": False,
        "can_approve_promotion": True,  # Human-in-the-loop gate
        "can_sign_off_rubric": True,
        "can_trigger_schedule_event": True,
    },
    "ld_partner": {
        "can_view_raw_interview_notes": False,  # Sees structured skill gaps only
        "can_view_promotion_committee_notes": False,
        "can_view_360_raw_attributed": False,
        "can_view_leave_medical_reason": False,
        "can_approve_promotion": False,
        "can_sign_off_rubric": False,
        "can_trigger_schedule_event": True,
    },
    "sme_assessor": {
        "can_view_raw_interview_notes": False,
        "can_view_promotion_committee_notes": False,
        "can_view_360_raw_attributed": False,
        "can_view_leave_medical_reason": False,
        "can_approve_promotion": False,
        "can_sign_off_rubric": True,  # Evaluates hands-on tasks & PoC demos
        "can_trigger_schedule_event": False,
    },
}

# Drift Monitoring Thresholds
PSI_WARNING_THRESHOLD = 0.15
PSI_CRITICAL_THRESHOLD = 0.25
SLIPPAGE_RATIO_ALERT = 0.20
RUBRIC_PASS_RATE_MIN = 0.70
