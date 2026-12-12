"""DPDP Act 2023 Compliance: PII detection & masking vault, consent/TTL metadata, and RBAC field projections."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from config.settings import DPDP_RETENTION_DAYS, RBAC_POLICY, VAULT_DIR


PII_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
    ("AADHAAR", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[MASKED_AADHAAR]"),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[MASKED_PAN]"),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[MASKED_EMAIL]"),
    ("PHONE", re.compile(r"(?:\+91[\s-]?)?[6-9]\d{9}\b"), "[MASKED_PHONE]"),
    ("COMPENSATION", re.compile(r"\b\d{1,3}\s*(?:LPA|INR|USD|CTC)\b", re.IGNORECASE), "[MASKED_COMPENSATION]"),
]

MEDICAL_TERMS_RE = re.compile(
    r"\b(hospitalized|surgery|diagnosis|medical certificate|illness|psychiatric|therapy|patient)\b",
    re.IGNORECASE,
)


class DPDPPrivacyGuard:
    """Scans, tokenizes, and scrubs PII/sensitive HR attributes while preserving RBAC projections."""

    def __init__(self, vault_dir: Path = VAULT_DIR) -> None:
        self.vault_dir = vault_dir
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.vault_file = self.vault_dir / "pii_token_vault.json"

    def scan_and_mask_text(self, text: str) -> Tuple[str, List[str]]:
        findings: List[str] = []
        masked = text
        for label, pattern, replacement in PII_PATTERNS:
            if pattern.search(masked):
                findings.append(label)
                masked = pattern.sub(replacement, masked)
        if MEDICAL_TERMS_RE.search(masked):
            findings.append("SENSITIVE_MEDICAL_TEXT")
            masked = "[MASKED_STATUTORY_LEAVE_REASON]"
        return masked, sorted(set(findings))

    def scrub_employee_profile(self, raw_profile: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        profile = copy.deepcopy(raw_profile)
        findings: List[str] = []

        summary_masked, f1 = self.scan_and_mask_text(profile.get("resume_summary", ""))
        profile["resume_summary"] = summary_masked
        findings.extend(f1)

        for sig in profile.get("feedback_signals", []):
            narr_masked, f2 = self.scan_and_mask_text(sig.get("narrative", ""))
            sig["narrative"] = narr_masked
            findings.extend(f2)

        # Store tokenized identity mapping in isolated DPDP vault (never in OLAP/Vector)
        token_id = "TOK-" + hashlib.sha256(profile["employee_id"].encode("utf-8")).hexdigest()[:10]
        self._record_vault_entry(
            token_id=token_id,
            employee_id=profile["employee_id"],
            consent_granted=bool(profile.get("consent_dpdp_granted", False)),
            purpose=profile.get("consent_purpose", "unspecified"),
            retention_days=DPDP_RETENTION_DAYS["resumes"],
        )

        profile["dpdp_metadata"] = {
            "pii_token_id": token_id,
            "consent_granted": bool(profile.get("consent_dpdp_granted", False)),
            "purpose_limitation": profile.get("consent_purpose", "unspecified"),
            "retention_ttl_days": DPDP_RETENTION_DAYS["resumes"],
            "scrubbed_at": datetime.now(timezone.utc).isoformat(),
            "pii_detected": sorted(set(findings)),
        }
        return profile, sorted(set(findings))

    def scrub_schedule_feed(self, raw_schedule: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        schedule = copy.deepcopy(raw_schedule)
        findings: List[str] = []
        reason = schedule.get("leave_reason_raw")
        if reason:
            masked_reason, f = self.scan_and_mask_text(reason)
            if f:
                findings.extend(f)
            # DPDP data minimization: never carry raw leave reasons beyond Bronze
            schedule["leave_reason_masked"] = masked_reason if masked_reason == "[MASKED_STATUTORY_LEAVE_REASON]" else "[APPROVED_LEAVE_REDACTED]"
            schedule.pop("leave_reason_raw", None)
        else:
            schedule["leave_reason_masked"] = None
        return schedule, sorted(set(findings))

    def _record_vault_entry(
        self,
        token_id: str,
        employee_id: str,
        consent_granted: bool,
        purpose: str,
        retention_days: int,
    ) -> None:
        vault: Dict[str, Any] = {}
        if self.vault_file.exists():
            vault = json.loads(self.vault_file.read_text(encoding="utf-8"))
        vault[employee_id] = {
            "pii_token_id": token_id,
            "consent_granted": consent_granted,
            "purpose": purpose,
            "retention_ttl_days": retention_days,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.vault_file.write_text(json.dumps(vault, indent=2), encoding="utf-8")

    @staticmethod
    def project_for_role(actor_role: str, profile: Dict[str, Any], plan: Dict[str, Any] | None = None) -> Dict[str, Any]:
        """Apply least-privilege RBAC projection across Employee, Manager, L&D Partner, and SME Assessor."""
        policy = RBAC_POLICY.get(actor_role, RBAC_POLICY["employee"])
        projected_profile = {
            "employee_id": profile["employee_id"],
            "display_name": profile["display_name"],
            "track": profile["track"],
            "target_jd_id": profile["target_jd_id"],
            "current_role": profile["current_role"],
            "verified_skills": profile.get("verified_skills", []),
        }

        if policy["can_view_raw_interview_notes"]:
            projected_profile["feedback_signals"] = profile.get("feedback_signals", [])
        else:
            # L&D Partner, SME Assessor, and Employee see anonymized/structured gap signals only
            projected_profile["feedback_signals_redacted"] = [
                {
                    "source_type": "structured_competency_gap",
                    "improvement_skills": [ia["skill"] for ia in sig.get("improvement_areas", [])],
                    "note": "Raw interview/promotion committee narrative restricted by RBAC policy.",
                }
                for sig in profile.get("feedback_signals", [])
            ]

        result: Dict[str, Any] = {
            "actor_role": actor_role,
            "rbac_permissions": policy,
            "profile": projected_profile,
        }
        if plan is not None:
            result["plan"] = plan
        return result
