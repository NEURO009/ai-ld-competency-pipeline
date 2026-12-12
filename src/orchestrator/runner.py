"""End-to-End Orchestrator: Ingestion -> Quality Gates/DPDP -> Feature Store -> Plan/Rubric -> Schedule Events -> Drift."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from config.settings import (
    ACTIVE_JD_VERSIONS,
    ARTIFACTS_DIR,
    DATASET_VERSION,
    EVENTS_DIR,
    FEATURE_DEF_VERSION,
    LOGS_DIR,
    PIPELINE_VERSION,
    RULESET_VERSION,
    SYNTHETIC_DIR,
)
from src.engine.planner import PlanGenerationEngine
from src.engine.scheduler import DynamicScheduleEngine
from src.features.feature_store import UnifiedFeatureStore
from src.ingestion.pipeline import IngestionPipeline
from src.monitoring.drift import DriftMonitor
from src.storage.bronze import BronzeStore
from src.storage.olap_duckdb import OLAPWarehouse
from src.storage.oltp_sqlite import OLTPStore
from src.storage.silver import SilverStore
from src.storage.vector_store import HybridVectorStore


def _configure_logger(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("ld_pipeline")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(fh)
    return logger


class EndToEndOrchestrator:
    """Coordinates full pipeline lifecycle with stage-level JSON logs, versioning, and audit lineage."""

    def __init__(self) -> None:
        self.bronze = BronzeStore()
        self.silver = SilverStore()
        self.olap = OLAPWarehouse()
        self.oltp = OLTPStore()
        self.vector_store = HybridVectorStore()

        self.ingestion = IngestionPipeline(self.bronze, self.silver, self.olap, self.vector_store)
        self.feature_store = UnifiedFeatureStore(self.silver, self.olap, self.oltp)
        self.planner = PlanGenerationEngine(self.silver, self.olap, self.oltp, self.vector_store)
        self.scheduler = DynamicScheduleEngine(self.silver, self.olap, self.oltp)
        self.drift_monitor = DriftMonitor()
        self.logger = _configure_logger(LOGS_DIR / "pipeline_execution.jsonl")

    def _log_stage(self, run_id: str, stage: str, status: str, payload: Dict[str, Any]) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": run_id,
            "stage": stage,
            "status": status,
            "payload": payload,
        }
        self.logger.info(json.dumps(entry, ensure_ascii=False))

    def reset_stores(self) -> None:
        self.bronze.clear_all()
        self.silver.clear_all()
        self.olap.reset()
        self.oltp.reset()
        self.vector_store.clear_all()

    def run_full_pipeline(self, reset: bool = True, apply_sample_events: bool = True) -> Dict[str, Any]:
        run_id = f"E2E-{uuid.uuid4().hex[:8]}"
        if reset:
            self.reset_stores()

        # Register versions in OLTP version registry (Task 6: Versioning & Rollback)
        self.oltp.register_version("pipeline", PIPELINE_VERSION, {"owner": "L&D AI Platform"})
        self.oltp.register_version("dataset", DATASET_VERSION, {"source": "synthetic_enterprise_v1"})
        self.oltp.register_version("feature_definitions", FEATURE_DEF_VERSION, {"skew_guard": "shared_transforms_py"})
        self.oltp.register_version("scoring_ruleset", RULESET_VERSION, {"jd_versions": ACTIVE_JD_VERSIONS})

        # Stage 1 & 2: Multi-source Ingestion + Quality Gates + DPDP Scrubbing
        ing_summary = self.ingestion.run(SYNTHETIC_DIR, run_id=run_id)
        self._log_stage(run_id, "1_ingestion_quality_dpdp", "SUCCESS", ing_summary["counts"])

        # Stage 3: Unified Feature Store (Offline DuckDB + Online SQLite) + Safeguard Audits
        features = self.feature_store.materialize_all(run_id=run_id)
        parity_checks = {eid: self.feature_store.verify_offline_online_parity(eid) for eid in features}
        fairness_checks = {eid: self.feature_store.verify_fairness_invariance(eid) for eid in features}
        self._log_stage(
            run_id,
            "2_feature_store_and_safeguards",
            "SUCCESS",
            {
                "employees_materialized": list(features.keys()),
                "all_parity_ok": all(v["parity_ok"] for v in parity_checks.values()),
                "all_fairness_invariant": all(v["fairness_invariant"] for v in fairness_checks.values()),
            },
        )

        # Stage 4: Personalized Plan & Post-Training Evaluation Rubric Generation (v1)
        plans_v1 = self.planner.generate_all_plans(run_id=run_id)
        self._log_stage(run_id, "3_plan_and_rubric_generation", "SUCCESS", {"plans_v1": list(plans_v1.keys())})

        # Stage 5: Event-Driven Dynamic Schedule Recalculation (v1 -> v2)
        schedule_updates: List[Dict[str, Any]] = []
        if apply_sample_events:
            events_path = EVENTS_DIR / "schedule_disruption_events.json"
            events = json.loads(events_path.read_text(encoding="utf-8"))
            for evt in events:
                if evt["employee_id"] in plans_v1:
                    res = self.scheduler.apply_disruption_event(evt)
                    schedule_updates.append(res["timeline_diff"])
            self._log_stage(
                run_id,
                "4_event_driven_schedule_recalc",
                "SUCCESS",
                {"events_processed": len(schedule_updates), "diffs": [d["diff_id"] for d in schedule_updates]},
            )

        # Stage 6: Drift & Continual-Learning Monitoring
        drift_report = self.drift_monitor.evaluate_drift()
        self._log_stage(
            run_id,
            "5_drift_monitoring",
            "ALERT" if drift_report["retraining_recommended"] else "SUCCESS",
            {"alert_count": len(drift_report["alerts"]), "retraining_recommended": drift_report["retraining_recommended"]},
        )

        # Collect final operational & analytical state
        active_plans = {eid: self.oltp.get_active_plan(eid) for eid in features}
        output_bundle = {
            "run_id": run_id,
            "versions": self.oltp.get_version_registry(),
            "ingestion_summary": ing_summary,
            "quarantined_records": self.silver.list_all_quarantine(),
            "adhoc_reconciled": list(self.silver.read_silver("adhoc_reconciled").values()),
            "features": features,
            "parity_checks": parity_checks,
            "fairness_checks": fairness_checks,
            "olap_fairness_parity": self.olap.query_fairness_parity(),
            "olap_track_summary": self.olap.query_track_summary(),
            "plans_v1": plans_v1,
            "active_plans": active_plans,
            "schedule_diffs": schedule_updates,
            "drift_report": drift_report,
        }

        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        (ARTIFACTS_DIR / "sample_outputs.json").write_text(
            json.dumps(output_bundle, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return output_bundle
