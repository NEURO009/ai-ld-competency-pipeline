"""Multi-source Ingestion Pipeline with retries, Bronze landing, Quality Gates, DPDP scrubbing, and Silver/Vector promotion."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from config.settings import SYNTHETIC_DIR
from src.ingestion.adhoc_reconciler import AdhocDocumentReconciler
from src.models.schemas import JobDescriptionInput, LearningModuleInput
from src.quality.gates import QualityGateEngine
from src.quality.privacy_dpdp import DPDPPrivacyGuard
from src.storage.bronze import BronzeStore
from src.storage.olap_duckdb import OLAPWarehouse
from src.storage.silver import SilverStore
from src.storage.vector_store import HybridVectorStore


def retry_with_backoff(fn: Callable[[], Any], max_attempts: int = 3, base_delay: float = 0.05) -> Tuple[Any, int]:
    """Execute ingestion step with bounded exponential backoff retries."""
    attempts = 0
    while True:
        attempts += 1
        try:
            return fn(), attempts
        except Exception:
            if attempts >= max_attempts:
                raise
            time.sleep(base_delay * (2 ** (attempts - 1)))


class IngestionPipeline:
    """Ingests all 4 source categories into Bronze, validates/scrubs into Silver/Quarantine, and updates OLAP + Vector."""

    def __init__(
        self,
        bronze: BronzeStore | None = None,
        silver: SilverStore | None = None,
        olap: OLAPWarehouse | None = None,
        vector_store: HybridVectorStore | None = None,
    ) -> None:
        self.bronze = bronze or BronzeStore()
        self.silver = silver or SilverStore()
        self.olap = olap or OLAPWarehouse()
        self.vector_store = vector_store or HybridVectorStore()
        self.privacy_guard = DPDPPrivacyGuard()
        self.quality_gate = QualityGateEngine(self.privacy_guard)
        self.reconciler = AdhocDocumentReconciler()

    @staticmethod
    def _load_json(path: Path) -> List[Dict[str, Any]]:
        return json.loads(path.read_text(encoding="utf-8"))

    def run(self, data_dir: Path = SYNTHETIC_DIR, run_id: str | None = None) -> Dict[str, Any]:
        run_id = run_id or f"RUN-{uuid.uuid4().hex[:8]}"
        audit_events: List[Dict[str, Any]] = []

        # Load the 4 categories from synthetic/enterprise feeds
        raw_profiles, p_attempts = retry_with_backoff(lambda: self._load_json(data_dir / "employee_profiles.json"))
        raw_jds, j_attempts = retry_with_backoff(lambda: self._load_json(data_dir / "job_descriptions.json"))
        raw_catalogue, c_attempts = retry_with_backoff(lambda: self._load_json(data_dir / "learning_catalogue.json"))
        raw_schedules, s_attempts = retry_with_backoff(lambda: self._load_json(data_dir / "schedule_feeds.json"))
        raw_adhoc, a_attempts = retry_with_backoff(lambda: self._load_json(data_dir / "adhoc_documents.json"))

        # Category 1a: Job Descriptions -> Bronze & Silver
        jds_silver: Dict[str, Dict[str, Any]] = {}
        for jd in raw_jds:
            self.bronze.append_record("job_descriptions", jd["jd_id"], jd, "hrms_jd_catalog", run_id)
            JobDescriptionInput.model_validate(jd)
            jds_silver[jd["jd_id"]] = jd
        self.silver.write_silver("job_descriptions", jds_silver)

        # Category 2: Learning & Rubric Catalogue -> Bronze & Silver
        cat_silver: Dict[str, Dict[str, Any]] = {}
        for mod in raw_catalogue:
            self.bronze.append_record("learning_catalogue", mod["module_id"], mod, "lms_catalogue", run_id)
            LearningModuleInput.model_validate(mod)
            cat_silver[mod["module_id"]] = mod
        self.silver.write_silver("learning_catalogue", cat_silver)

        # Category 3: Schedule & Workload Feeds -> Bronze & Silver (DPDP-scrubbed)
        schedules_silver: Dict[str, Dict[str, Any]] = {}
        schedule_pii_flags: Dict[str, List[str]] = {}
        for sch in raw_schedules:
            self.bronze.append_record("schedule_feeds", sch["schedule_feed_id"], sch, "hrms_schedule_feed", run_id)
            scrubbed_sch, sch_pii = self.privacy_guard.scrub_schedule_feed(sch)
            schedules_silver[sch["schedule_feed_id"]] = scrubbed_sch
            if sch_pii:
                schedule_pii_flags[sch["schedule_feed_id"]] = sch_pii
        self.silver.write_silver("schedule_feeds", schedules_silver)

        # Category 1b: Employee Profiles -> Bronze -> Quality Gate & DPDP -> Silver / Quarantine
        profiles_silver: Dict[str, Dict[str, Any]] = {}
        quarantined_profiles: List[Dict[str, Any]] = []
        gate_results: List[Dict[str, Any]] = []

        for prof in raw_profiles:
            self.bronze.append_record("employee_profiles", prof["employee_id"], prof, "hrms_workday_profile", run_id)
            res, clean_prof = self.quality_gate.validate_employee_bundle(prof, jds_silver, schedules_silver)

            # Also merge schedule PII findings if any (e.g. medical certificate text in schedule feed)
            sch_id = prof.get("schedule_feed_id", "")
            if sch_id in schedule_pii_flags:
                res.pii_findings = sorted(set(res.pii_findings + schedule_pii_flags[sch_id]))

            gate_dict = res.model_dump()
            gate_results.append(gate_dict)

            if res.passed and clean_prof is not None:
                profiles_silver[prof["employee_id"]] = clean_prof
                self.olap.upsert_employee_dim(clean_prof, schedules_silver[clean_prof["schedule_feed_id"]])
            else:
                quarantined_profiles.append(
                    {
                        "employee_id": prof["employee_id"],
                        "display_name": prof.get("display_name", "UNKNOWN"),
                        "track": prof.get("track", "unknown"),
                        "gate_result": gate_dict,
                    }
                )

        self.silver.write_silver("employee_profiles", profiles_silver)
        self.silver.write_quarantine("employee_profiles", quarantined_profiles)

        # Category 4: Adhoc Documents (Week-1 unsaid notes, KT transcripts, PoC briefs) -> Bronze & Reconciled Silver
        adhoc_reconciled: Dict[str, Dict[str, Any]] = {}
        for doc in raw_adhoc:
            brz_meta = self.bronze.append_record("adhoc_documents", doc["doc_id"], doc, doc["source_system"], run_id)
            bronze_id = brz_meta.get("bronze_id") or f"BRZ-ADHO-{doc['doc_id']}"
            emp_id = doc["employee_id"]
            if emp_id not in profiles_silver:
                continue  # Never reconcile adhoc docs onto quarantined employees
            masked_text, _ = self.privacy_guard.scan_and_mask_text(doc["raw_text"])
            doc_masked = dict(doc)
            doc_masked["raw_text"] = masked_text
            jd_obj = jds_silver[doc["target_jd_id"]]
            reconciled = self.reconciler.reconcile(doc_masked, jd_obj, bronze_id)
            adhoc_reconciled[doc["doc_id"]] = reconciled
        self.silver.write_silver("adhoc_reconciled", adhoc_reconciled)

        # Index JDs, Modules/Rubrics, and Reconciled Adhoc Docs in Vector/Document Store
        vector_docs: List[Dict[str, Any]] = []
        for jd in jds_silver.values():
            if jd["status"] != "ACTIVE":
                continue
            vector_docs.append(
                {
                    "doc_id": jd["jd_id"],
                    "doc_type": "job_description",
                    "text": f"{jd['role_title']} {jd['role_summary']} skills: {' '.join(jd['required_skills'])}",
                    "provenance": {"source": "silver.job_descriptions", "jd_version": jd["jd_version"]},
                    "metadata": {"tracks": ["onboarding", "promotion", "workstack_poc"]},
                }
            )
        for mod in cat_silver.values():
            rubric_text = " ".join(mod["evaluation_template"]["rubric_criteria"])
            vector_docs.append(
                {
                    "doc_id": mod["module_id"],
                    "doc_type": "learning_module",
                    "text": f"{mod['title']} {mod['summary']} skills: {' '.join(mod['skills_covered'])} rubric: {rubric_text}",
                    "provenance": {"source": "silver.learning_catalogue", "reviewer_role": mod["evaluation_template"]["reviewer_role"]},
                    "metadata": {"tracks": mod["tracks"], "skills": mod["skills_covered"]},
                }
            )
        for rec in adhoc_reconciled.values():
            vector_docs.append(
                {
                    "doc_id": rec["doc_id"],
                    "doc_type": "adhoc_reconciled",
                    "text": " ".join(rec["parsed_clauses"]) + " " + " ".join(rec["all_implied_skills"]),
                    "provenance": rec["provenance"],
                    "metadata": {"employee_id": rec["employee_id"], "tracks": ["onboarding", "promotion", "workstack_poc"]},
                }
            )
        indexed_count = self.vector_store.upsert_documents(vector_docs)

        # Stage audit log in OLAP
        summary = {
            "run_id": run_id,
            "retries_used": {
                "profiles": p_attempts,
                "jds": j_attempts,
                "catalogue": c_attempts,
                "schedules": s_attempts,
                "adhoc": a_attempts,
            },
            "counts": {
                "profiles_raw": len(raw_profiles),
                "profiles_silver_passed": len(profiles_silver),
                "profiles_quarantined": len(quarantined_profiles),
                "jds_total": len(jds_silver),
                "catalogue_modules": len(cat_silver),
                "schedules": len(schedules_silver),
                "adhoc_reconciled": len(adhoc_reconciled),
                "vector_docs_indexed": indexed_count,
            },
            "gate_results": gate_results,
        }
        self.olap.record_stage_audit(
            run_id=run_id,
            stage="ingestion_and_quality_gates",
            status="SUCCESS",
            records_in=len(raw_profiles),
            records_out=len(profiles_silver),
            quarantined=len(quarantined_profiles),
            details=summary["counts"],
        )
        audit_events.append(summary)
        return summary
