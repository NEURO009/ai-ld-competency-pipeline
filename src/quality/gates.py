"""Automated Data Profiling & Quality Gates: Schema, JD version, feedback conflict, schedule & PII gates."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from config.settings import (
    ACTIVE_JD_VERSIONS,
    FEEDBACK_CONFLICT_RATING_HIGH,
    STALE_JD_CUTOFF_YEAR,
)
from src.models.schemas import (
    EmployeeProfileInput,
    QualityGateResult,
    QualityViolation,
    ScheduleFeedInput,
)
from src.quality.privacy_dpdp import DPDPPrivacyGuard


NEGATIVE_NARRATIVE_KEYWORDS = re.compile(
    r"\b(critical failure|severe production outage|cannot deploy|lacks core|unacceptable|failed probation)\b",
    re.IGNORECASE,
)


class QualityGateEngine:
    """Validates Silver-bound records and routes failing records cleanly to Quarantine."""

    def __init__(self, privacy_guard: DPDPPrivacyGuard | None = None) -> None:
        self.privacy_guard = privacy_guard or DPDPPrivacyGuard()

    def validate_employee_bundle(
        self,
        raw_profile: Dict[str, Any],
        jds_by_id: Dict[str, Dict[str, Any]],
        schedules_by_id: Dict[str, Dict[str, Any]],
    ) -> Tuple[QualityGateResult, Dict[str, Any] | None]:
        record_id = str(raw_profile.get("employee_id", "UNKNOWN"))
        violations: List[QualityViolation] = []

        # 1. Mandatory Pydantic schema validation
        try:
            EmployeeProfileInput.model_validate(raw_profile)
        except Exception as exc:
            violations.append(
                QualityViolation(
                    rule_id="QG-SCHEMA-001",
                    severity="BLOCKING",
                    field="profile_schema",
                    message=f"Schema validation error: {exc}",
                )
            )

        # 2. DPDP Consent & Purpose check
        if not raw_profile.get("consent_dpdp_granted", False) or not str(raw_profile.get("consent_purpose", "")).strip():
            violations.append(
                QualityViolation(
                    rule_id="QG-DPDP-002",
                    severity="BLOCKING",
                    field="consent_dpdp_granted",
                    message="Missing explicit DPDP consent or purpose limitation metadata.",
                )
            )

        # 3. Target JD existence & version freshness check
        target_jd_id = str(raw_profile.get("target_jd_id", "")).strip()
        jd_version = str(raw_profile.get("jd_version", "")).strip()
        if not target_jd_id or target_jd_id not in jds_by_id:
            violations.append(
                QualityViolation(
                    rule_id="QG-JD-003",
                    severity="BLOCKING",
                    field="target_jd_id",
                    message=f"Missing or unknown target_jd_id '{target_jd_id}'.",
                )
            )
        else:
            jd_doc = jds_by_id[target_jd_id]
            eff_year = int(str(jd_doc.get("effective_date", "1970"))[:4])
            if jd_doc.get("status") != "ACTIVE" or eff_year <= STALE_JD_CUTOFF_YEAR:
                violations.append(
                    QualityViolation(
                        rule_id="QG-JD-004",
                        severity="BLOCKING",
                        field="target_jd_id",
                        message=f"Outdated/DEPRECATED JD '{target_jd_id}' (effective {jd_doc.get('effective_date')}).",
                    )
                )
            if not jd_version or (target_jd_id in ACTIVE_JD_VERSIONS and jd_version != jd_doc.get("jd_version")):
                violations.append(
                    QualityViolation(
                        rule_id="QG-JD-005",
                        severity="BLOCKING",
                        field="jd_version",
                        message=f"Missing or mismatched jd_version '{jd_version}' (expected '{jd_doc.get('jd_version')}').",
                    )
                )

        # 4. Schedule feed availability & validity check
        schedule_id = str(raw_profile.get("schedule_feed_id", "")).strip()
        if not schedule_id or schedule_id not in schedules_by_id:
            violations.append(
                QualityViolation(
                    rule_id="QG-SCH-006",
                    severity="BLOCKING",
                    field="schedule_feed_id",
                    message=f"Missing or unlinked schedule feed '{schedule_id}'.",
                )
            )
        else:
            try:
                ScheduleFeedInput.model_validate(schedules_by_id[schedule_id])
            except Exception as exc:
                violations.append(
                    QualityViolation(
                        rule_id="QG-SCH-007",
                        severity="BLOCKING",
                        field="schedule_feed",
                        message=f"Malformed schedule feed: {exc}",
                    )
                )

        # 5. Sharp conflict detection in feedback (high numeric rating vs severe negative narrative)
        for sig in raw_profile.get("feedback_signals", []):
            rating = float(sig.get("rating", 0.0))
            narrative = str(sig.get("narrative", ""))
            if rating >= FEEDBACK_CONFLICT_RATING_HIGH and NEGATIVE_NARRATIVE_KEYWORDS.search(narrative):
                violations.append(
                    QualityViolation(
                        rule_id="QG-CONFLICT-008",
                        severity="BLOCKING",
                        field="feedback_signals",
                        message=(
                            f"Sharp feedback conflict in '{sig.get('source')}': "
                            f"rating={rating}/5.0 contradicts severe negative narrative."
                        ),
                    )
                )

        # 6. DPDP PII scanning & scrubbing
        scrubbed_profile, pii_findings = self.privacy_guard.scrub_employee_profile(raw_profile)
        if any(tag in pii_findings for tag in ("AADHAAR", "PAN", "SENSITIVE_MEDICAL_TEXT")):
            violations.append(
                QualityViolation(
                    rule_id="QG-PII-009",
                    severity="BLOCKING",
                    field="resume_summary/feedback",
                    message=f"High-risk unredacted PII detected in raw payload: {pii_findings}. Routed to quarantine after masking.",
                )
            )
        elif pii_findings:
            violations.append(
                QualityViolation(
                    rule_id="QG-PII-010",
                    severity="WARNING",
                    field="text_fields",
                    message=f"PII auto-masked before Silver promotion: {pii_findings}.",
                )
            )

        has_blocking = any(v.severity == "BLOCKING" for v in violations)
        if has_blocking:
            result = QualityGateResult(
                record_id=record_id,
                category="employee_profiles",
                passed=False,
                action="QUARANTINED",
                pii_findings=pii_findings,
                violations=violations,
                fallback_note=(
                    "Record isolated from feature pipeline & plan engine. "
                    "Fallback: Emit safe L&D partner review ticket; do NOT generate automated competency score."
                ),
            )
            return result, None

        result = QualityGateResult(
            record_id=record_id,
            category="employee_profiles",
            passed=True,
            action="PROMOTED_TO_SILVER",
            pii_findings=pii_findings,
            violations=violations,
            fallback_note=None,
        )
        return result, scrubbed_profile
