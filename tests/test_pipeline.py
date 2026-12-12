"""End-to-end verification tests covering Quality Gates, DPDP/RBAC, Skew, Leakage, Fairness, Planner, Scheduler & API."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import EVENTS_DIR, SLA_SCHEDULE_RECALC_MS
from src.api.app import app
from src.orchestrator.runner import EndToEndOrchestrator


def test_end_to_end_pipeline_quality_features_plans_schedule_and_rollback() -> None:
    orch = EndToEndOrchestrator()
    bundle = orch.run_full_pipeline(reset=True, apply_sample_events=False)

    # 1. Ingestion & Quality Gates: 4 valid profiles (101, 102, 103, LEAK-901), 2 quarantined (BAD-999, BAD-998)
    counts = bundle["ingestion_summary"]["counts"]
    assert counts["profiles_silver_passed"] == 4
    assert counts["profiles_quarantined"] == 2

    quarantined_ids = {q["employee_id"] for q in bundle["quarantined_records"]}
    assert quarantined_ids == {"EMP-BAD-999", "EMP-BAD-998"}

    bad999 = next(q for q in bundle["quarantined_records"] if q["employee_id"] == "EMP-BAD-999")
    bad999_rules = {v["rule_id"] for v in bad999["gate_result"]["violations"]}
    assert "QG-JD-004" in bad999_rules
    assert "QG-CONFLICT-008" in bad999_rules
    assert "QG-PII-009" in bad999_rules
    assert "AADHAAR" in bad999["gate_result"]["pii_findings"]
    assert "PAN" in bad999["gate_result"]["pii_findings"]
    assert "SENSITIVE_MEDICAL_TEXT" in bad999["gate_result"]["pii_findings"]

    # 2. Adhoc Week-1 unsaid expectations & PoC brief reconciliation
    reconciled_ids = {d["doc_id"] for d in bundle["adhoc_reconciled"]}
    assert {"ADHOC-W1-101", "ADHOC-KT-102", "ADHOC-POC-103"}.issubset(reconciled_ids)

    # 3. Skew Prevention (Offline DuckDB == Online SQLite)
    for eid, parity in bundle["parity_checks"].items():
        assert parity["parity_ok"] is True, f"Skew detected for {eid}: {parity}"
        assert parity["max_abs_diff"] < 1e-6

    # 4. Data Leakage Guard (EMP-LEAK-901 future 2027 post-training outcome blocked)
    leak_features = bundle["features"]["EMP-LEAK-901"]
    assert leak_features["leakage_blocked_count"] == 1
    assert "FUTURE_POST_TRAINING_OUTCOME" in leak_features["leakage_blocked_sources"]

    # 5. Fairness Invariance across rotational shifts and approved leave
    for eid, fair in bundle["fairness_checks"].items():
        assert fair["fairness_invariant"] is True, f"Fairness violation for {eid}: {fair}"

    # 6. Plans & Rubrics across all 3 journeys + Prerequisite DAG Order
    for eid in ("EMP-101", "EMP-102", "EMP-103"):
        plan = bundle["active_plans"][eid]
        assert plan["plan_version"] == 1
        assert plan["human_approval_required"] is True
        assert "AWAITING" in plan["human_approval_status"]
        assert len(plan["modules"]) >= 3

        seen_weeks = {}
        for idx, mod in enumerate(plan["modules"], start=1):
            assert mod["order_index"] == idx
            assert mod["evaluation_criteria"]["task_title"]
            assert len(mod["evaluation_criteria"]["rubric_criteria"]) >= 2
            assert mod["evaluation_criteria"]["reviewer_role"] in ("manager", "sme_assessor")
            for pre in mod["prerequisites"]:
                if pre in seen_weeks:
                    assert mod["assigned_week"] >= seen_weeks[pre]
            seen_weeks[mod["module_id"]] = mod["assigned_week"]

    # 7. Event-Driven Schedule Recalculation (6.0h -> 1.5h release crunch for EMP-101)
    events = json.loads((EVENTS_DIR / "schedule_disruption_events.json").read_text(encoding="utf-8"))
    crunch_evt = next(e for e in events if e["event_id"] == "EVT-CRUNCH-101")
    recalc_res = orch.scheduler.apply_disruption_event(crunch_evt)
    diff = recalc_res["timeline_diff"]
    updated_plan = recalc_res["updated_plan"]

    assert diff["from_version"] == 1
    assert diff["to_version"] == 2
    assert diff["prerequisite_order_preserved"] is True
    assert diff["latency_ms"] < SLA_SCHEDULE_RECALC_MS
    assert any(m["shifted"] and m["shift_days"] > 0 for m in diff["module_diffs"])
    assert updated_plan["plan_version"] == 2

    # 8. Rollback capability (v2 -> v1)
    restored = orch.oltp.rollback_plan("EMP-101", 1)
    assert restored is not None
    assert restored["plan_version"] == 1

    # 9. Drift Monitoring
    drift = bundle["drift_report"]
    assert drift["retraining_recommended"] is True
    assert len(drift["alerts"]) >= 3


def test_api_endpoints_and_rbac_enforcement() -> None:
    client = TestClient(app)

    res_run = client.post("/api/pipeline/run?reset=true&apply_sample_events=true")
    assert res_run.status_code == 200

    res_ov = client.get("/api/overview")
    assert res_ov.status_code == 200
    assert res_ov.json()["counts"]["quarantined_records"] == 2

    # RBAC check: L&D partner sees redacted feedback; Manager sees full feedback
    res_ld = client.get("/api/plans/EMP-101?actor_role=ld_partner")
    assert res_ld.status_code == 200
    assert "feedback_signals_redacted" in res_ld.json()["profile"]
    assert "feedback_signals" not in res_ld.json()["profile"]

    res_mgr = client.get("/api/plans/EMP-101?actor_role=manager")
    assert res_mgr.status_code == 200
    assert "feedback_signals" in res_mgr.json()["profile"]

    # RBAC check: Employee cannot sign off / approve plan
    res_deny = client.post(
        "/api/plans/EMP-101/human-review",
        json={"reviewer_role": "employee", "status": "APPROVED", "notes": "self-approve"},
    )
    assert res_deny.status_code == 403

    # Manager can approve plan
    res_ok = client.post(
        "/api/plans/EMP-101/human-review",
        json={"reviewer_role": "manager", "status": "APPROVED_BY_MANAGER", "notes": "LGTM"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["plan"]["human_approval_status"] == "APPROVED_BY_MANAGER"
