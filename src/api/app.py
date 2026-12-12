"""FastAPI Application exposing ingestion, quality gates, RBAC, feature store, plans, and live schedule events."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config.settings import EVENTS_DIR, RBAC_POLICY
from src.models.schemas import PersonaRole, ScheduleDisruptionEvent
from src.orchestrator.runner import EndToEndOrchestrator
from src.quality.privacy_dpdp import DPDPPrivacyGuard


orchestrator = EndToEndOrchestrator()
privacy_guard = DPDPPrivacyGuard()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not orchestrator.silver.read_silver("employee_profiles"):
        orchestrator.run_full_pipeline(reset=True, apply_sample_events=False)
    yield


app = FastAPI(
    title="Enterprise L&D Competency, Onboarding & Career Progression Pipeline (Group 64)",
    version="1.2.0",
    description=(
        "End-to-End Governed Data & Feature Pipeline with DPDP Controls, Unified Feature Store & Dynamic Scheduling. "
        "Group 64: Navneet Sharma (2025AC05038), Neelabh Sharma (2025AC05304), "
        "Prasanna Venkatesan Gopinathan (2025AC05356), Palla Jairam (2025AD05086), Nikhil Sharma (2025AC05986)."
    ),
    lifespan=lifespan,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class HumanApprovalRequest(BaseModel):
    reviewer_role: PersonaRole
    status: str
    notes: str = ""


class CustomQualityGateTestRequest(BaseModel):
    employee_id: str = "EMP-CUSTOM-TEST"
    display_name: str = "Live Demo Probe"
    track: str = "onboarding"
    target_jd_id: str = "JD-PLAT-2026-v3"
    jd_version: str = "2026.3"
    consent_dpdp_granted: bool = True
    consent_purpose: str = "ld_onboarding_competency_plan"
    resume_summary: str = "Python FastAPI engineer."
    rating: float = 4.2
    narrative: str = "Strong backend fundamentals."
    schedule_feed_id: str = "SCH-101"


@app.get("/")
def serve_console() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/pipeline/run")
def run_pipeline(reset: bool = True, apply_sample_events: bool = False) -> Dict[str, Any]:
    return orchestrator.run_full_pipeline(reset=reset, apply_sample_events=apply_sample_events)


@app.get("/api/overview")
def get_overview() -> Dict[str, Any]:
    profiles = orchestrator.silver.read_silver("employee_profiles")
    quarantine = orchestrator.silver.list_all_quarantine()
    adhoc = list(orchestrator.silver.read_silver("adhoc_reconciled").values())
    diffs = orchestrator.oltp.list_timeline_diffs()
    drift = orchestrator.drift_monitor.evaluate_drift()
    return {
        "versions": orchestrator.oltp.get_version_registry(),
        "counts": {
            "silver_employees": len(profiles),
            "quarantined_records": len(quarantine),
            "adhoc_reconciled": len(adhoc),
            "schedule_recalculations": len(diffs),
        },
        "olap_track_summary": orchestrator.olap.query_track_summary(),
        "olap_fairness_parity": orchestrator.olap.query_fairness_parity(),
        "drift_alert_count": len(drift["alerts"]),
        "rbac_logs": orchestrator.oltp.list_rbac_logs(15),
    }


@app.get("/api/quality-gates")
def get_quality_gates() -> Dict[str, Any]:
    profiles = orchestrator.silver.read_silver("employee_profiles")
    quarantine = orchestrator.silver.list_all_quarantine()
    return {
        "silver_passed": [
            {
                "employee_id": eid,
                "display_name": p["display_name"],
                "track": p["track"],
                "target_jd_id": p["target_jd_id"],
                "dpdp_metadata": p.get("dpdp_metadata", {}),
            }
            for eid, p in profiles.items()
        ],
        "quarantined": quarantine,
        "adhoc_reconciled": list(orchestrator.silver.read_silver("adhoc_reconciled").values()),
    }


@app.post("/api/quality-gates/probe")
def test_quality_gate_probe(req: CustomQualityGateTestRequest) -> Dict[str, Any]:
    jds = orchestrator.silver.read_silver("job_descriptions")
    schedules = orchestrator.silver.read_silver("schedule_feeds")
    raw = {
        "employee_id": req.employee_id,
        "display_name": req.display_name,
        "track": req.track,
        "target_jd_id": req.target_jd_id,
        "jd_version": req.jd_version,
        "as_of_timestamp": "2026-12-12T09:00:00Z",
        "consent_dpdp_granted": req.consent_dpdp_granted,
        "consent_purpose": req.consent_purpose,
        "current_role": "Engineer",
        "current_stack": ["python"],
        "verified_skills": ["python"],
        "resume_summary": req.resume_summary,
        "feedback_signals": [
            {
                "source": "live_probe",
                "timestamp": "2026-12-01T10:00:00Z",
                "rating": req.rating,
                "positives": [],
                "improvement_areas": [],
                "narrative": req.narrative,
            }
        ],
        "schedule_feed_id": req.schedule_feed_id,
    }
    res, clean = orchestrator.ingestion.quality_gate.validate_employee_bundle(raw, jds, schedules)
    return {"gate_result": res.model_dump(), "scrubbed_preview": clean}


@app.get("/api/features")
def get_features() -> Dict[str, Any]:
    profiles = orchestrator.silver.read_silver("employee_profiles")
    registry = orchestrator.feature_store.get_registry()
    records = {}
    parity = {}
    fairness = {}
    for eid in profiles:
        records[eid] = orchestrator.feature_store.get_online_features(eid)
        parity[eid] = orchestrator.feature_store.verify_offline_online_parity(eid)
        fairness[eid] = orchestrator.feature_store.verify_fairness_invariance(eid)
    return {
        "registry": registry,
        "online_features": records,
        "skew_parity": parity,
        "fairness_invariance": fairness,
    }


@app.get("/api/plans/{employee_id}")
def get_employee_plan(
    employee_id: str,
    actor_role: PersonaRole = Query(default="ld_partner"),
) -> Dict[str, Any]:
    profiles = orchestrator.silver.read_silver("employee_profiles")
    if employee_id not in profiles:
        raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not in Silver (may be quarantined).")
    plan = orchestrator.oltp.get_active_plan(employee_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not generated yet.")

    policy = RBAC_POLICY.get(actor_role, RBAC_POLICY["employee"])
    decision = "ALLOW_FULL" if policy["can_view_raw_interview_notes"] else "ALLOW_REDACTED_RBAC"
    orchestrator.oltp.log_rbac_access(actor_role, f"/api/plans/{employee_id}", employee_id, decision)

    projected = privacy_guard.project_for_role(actor_role, profiles[employee_id], plan)
    projected["versions"] = [
        {
            "plan_version": v["plan_version"],
            "is_active": v["is_active"],
            "human_approval_status": v["human_approval_status"],
            "created_at": v["created_at"],
        }
        for v in orchestrator.oltp.get_plan_versions(employee_id)
    ]
    projected["timeline_diffs"] = orchestrator.oltp.list_timeline_diffs(employee_id)
    return projected


@app.post("/api/plans/{employee_id}/human-review")
def submit_human_review(employee_id: str, req: HumanApprovalRequest) -> Dict[str, Any]:
    policy = RBAC_POLICY.get(req.reviewer_role, {})
    if not policy.get("can_sign_off_rubric") and not policy.get("can_approve_promotion"):
        orchestrator.oltp.log_rbac_access(req.reviewer_role, "human_review_signoff", employee_id, "DENIED_RBAC")
        raise HTTPException(status_code=403, detail=f"Role '{req.reviewer_role}' is not authorized for sign-off.")
    updated = orchestrator.oltp.update_human_approval(employee_id, req.status, req.reviewer_role, req.notes)
    if not updated:
        raise HTTPException(status_code=404, detail="Active plan not found.")
    orchestrator.oltp.log_rbac_access(req.reviewer_role, "human_review_signoff", employee_id, "APPROVED_ACTION")
    return {"status": "UPDATED", "plan": updated}


@app.post("/api/plans/{employee_id}/rollback/{target_version}")
def rollback_plan_version(employee_id: str, target_version: int) -> Dict[str, Any]:
    restored = orchestrator.oltp.rollback_plan(employee_id, target_version)
    if not restored:
        raise HTTPException(status_code=404, detail=f"Version v{target_version} not found for '{employee_id}'.")
    return {"status": "ROLLED_BACK", "active_version": target_version, "plan": restored}


@app.get("/api/schedule/sample-events")
def list_sample_schedule_events() -> Any:
    return json.loads((EVENTS_DIR / "schedule_disruption_events.json").read_text(encoding="utf-8"))


@app.post("/api/schedule/event")
def trigger_schedule_event(event: ScheduleDisruptionEvent) -> Dict[str, Any]:
    try:
        return orchestrator.scheduler.apply_disruption_event(event.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/monitoring/drift")
def get_drift_report() -> Dict[str, Any]:
    return orchestrator.drift_monitor.evaluate_drift()


@app.get("/api/vector/search")
def search_vector_store(q: str, track: Optional[str] = None, top_k: int = 5) -> Dict[str, Any]:
    return {"query": q, "results": orchestrator.vector_store.search(q, top_k=top_k, track=track)}
