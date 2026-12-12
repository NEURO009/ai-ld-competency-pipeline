"""Unified Feature Store managing offline OLAP snapshots, online SQLite cache, and safeguard audits."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from config.settings import BASE_DIR
from src.features.transforms import compute_feature_vector
from src.storage.olap_duckdb import OLAPWarehouse
from src.storage.oltp_sqlite import OLTPStore
from src.storage.silver import SilverStore


NUMERIC_FEATURE_KEYS = [
    "jd_skill_match_score",
    "semantic_resume_jd_sim",
    "feedback_strength_score",
    "improvement_severity_score",
    "week1_unsaid_delta_score",
    "promotion_readiness_gap",
    "workstack_delta_score",
    "ramp_up_urgency_index",
    "weekly_available_hours",
    "high_load_window_ratio",
    "days_to_target_milestone",
    "shift_adjusted_bandwidth_norm",
]

FAIRNESS_PROTECTED_FITMENT_KEYS = [
    "jd_skill_match_score",
    "semantic_resume_jd_sim",
    "feedback_strength_score",
    "improvement_severity_score",
    "week1_unsaid_delta_score",
    "promotion_readiness_gap",
    "workstack_delta_score",
]


class UnifiedFeatureStore:
    """Dual offline/online feature store backed by shared transforms and feature_registry.json."""

    def __init__(
        self,
        silver: SilverStore | None = None,
        olap: OLAPWarehouse | None = None,
        oltp: OLTPStore | None = None,
        registry_path: Path | None = None,
    ) -> None:
        self.silver = silver or SilverStore()
        self.olap = olap or OLAPWarehouse()
        self.oltp = oltp or OLTPStore()
        self.registry_path = registry_path or (BASE_DIR / "config" / "feature_registry.json")

    def get_registry(self) -> Dict[str, Any]:
        return json.loads(self.registry_path.read_text(encoding="utf-8"))

    def materialize_all(self, run_id: str) -> Dict[str, Dict[str, Any]]:
        """Batch-materialize features for all Silver employees into BOTH Offline OLAP and Online OLTP."""
        profiles = self.silver.read_silver("employee_profiles")
        jds = self.silver.read_silver("job_descriptions")
        schedules = self.silver.read_silver("schedule_feeds")
        adhoc_all = list(self.silver.read_silver("adhoc_reconciled").values())

        materialized: Dict[str, Dict[str, Any]] = {}
        total_leaks_blocked = 0

        for emp_id, prof in profiles.items():
            jd = jds[prof["target_jd_id"]]
            sch = schedules[prof["schedule_feed_id"]]
            emp_adhoc = [d for d in adhoc_all if d["employee_id"] == emp_id]

            features = compute_feature_vector(prof, jd, sch, emp_adhoc)
            total_leaks_blocked += int(features["leakage_blocked_count"])

            # Write to Offline OLAP Warehouse
            self.olap.record_feature_snapshot(
                employee_id=emp_id,
                track=prof["track"],
                features=features,
                shift_type=sch.get("shift_type", "general_day"),
                leave_days=int(sch.get("approved_leave_days_next_30d", 0)),
            )
            # Write to Online Low-Latency OLTP Cache
            self.oltp.put_online_features(
                employee_id=emp_id,
                feature_def_version=features["feature_def_version"],
                as_of_ts=features["as_of_timestamp"],
                features=features,
            )
            materialized[emp_id] = features

        self.olap.record_stage_audit(
            run_id=run_id,
            stage="feature_engineering_and_store",
            status="SUCCESS",
            records_in=len(profiles),
            records_out=len(materialized),
            quarantined=0,
            details={"total_future_leakage_signals_blocked": total_leaks_blocked},
        )
        return materialized

    def get_online_features(self, employee_id: str) -> Dict[str, Any] | None:
        return self.oltp.get_online_features(employee_id)

    def verify_offline_online_parity(self, employee_id: str) -> Dict[str, Any]:
        """Prove zero training-serving skew between DuckDB offline store and SQLite online store."""
        online = self.oltp.get_online_features(employee_id)
        if not online:
            return {"employee_id": employee_id, "parity_ok": False, "reason": "Missing online features"}

        with self.olap._connect() as con:
            row = con.execute(
                """
                SELECT jd_skill_match_score, semantic_resume_jd_sim, feedback_strength_score,
                       improvement_severity_score, week1_unsaid_delta_score, promotion_readiness_gap,
                       workstack_delta_score, ramp_up_urgency_index, weekly_available_hours,
                       high_load_window_ratio, days_to_target_milestone, shift_adjusted_bandwidth_norm
                FROM fact_feature_snapshots
                WHERE employee_id = ?
                ORDER BY as_of_timestamp DESC LIMIT 1
                """,
                [employee_id],
            ).fetchone()

        if not row:
            return {"employee_id": employee_id, "parity_ok": False, "reason": "Missing offline snapshot"}

        max_diff = 0.0
        diffs: Dict[str, float] = {}
        for idx, key in enumerate(NUMERIC_FEATURE_KEYS):
            d = abs(float(row[idx]) - float(online[key]))
            diffs[key] = round(d, 9)
            max_diff = max(max_diff, d)

        return {
            "employee_id": employee_id,
            "parity_ok": max_diff < 1e-6,
            "max_abs_diff": max_diff,
            "feature_diffs": diffs,
        }

    def verify_fairness_invariance(self, employee_id: str) -> Dict[str, Any]:
        """Counterfactual check: prove rotational shift or 10 days approved leave causes 0.0 fitment penalty."""
        profiles = self.silver.read_silver("employee_profiles")
        jds = self.silver.read_silver("job_descriptions")
        schedules = self.silver.read_silver("schedule_feeds")
        adhoc_all = list(self.silver.read_silver("adhoc_reconciled").values())

        prof = profiles[employee_id]
        jd = jds[prof["target_jd_id"]]
        sch_orig = dict(schedules[prof["schedule_feed_id"]])
        emp_adhoc = [d for d in adhoc_all if d["employee_id"] == employee_id]

        f_orig = compute_feature_vector(prof, jd, sch_orig, emp_adhoc)

        sch_counterfactual = dict(sch_orig)
        sch_counterfactual["shift_type"] = "rotational_night"
        sch_counterfactual["approved_leave_days_next_30d"] = 10
        f_cf = compute_feature_vector(prof, jd, sch_counterfactual, emp_adhoc)

        deltas = {k: round(abs(f_orig[k] - f_cf[k]), 9) for k in FAIRNESS_PROTECTED_FITMENT_KEYS}
        return {
            "employee_id": employee_id,
            "fairness_invariant": all(v == 0.0 for v in deltas.values()),
            "fitment_deltas_under_night_shift_and_10d_leave": deltas,
            "schedule_bandwidth_orig": f_orig["weekly_available_hours"],
            "schedule_bandwidth_counterfactual": f_cf["weekly_available_hours"],
        }
