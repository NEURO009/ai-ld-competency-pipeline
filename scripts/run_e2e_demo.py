"""CLI entry point for End-to-End L&D Pipeline demonstration & verification."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.orchestrator.runner import EndToEndOrchestrator


def main() -> None:
    orch = EndToEndOrchestrator()
    bundle = orch.run_full_pipeline(reset=True, apply_sample_events=True)

    print("=" * 80)
    print(f"END-TO-END L&D PIPELINE RUN COMPLETED: {bundle['run_id']}")
    print("=" * 80)
    print("Ingestion Counts:", json.dumps(bundle["ingestion_summary"]["counts"], indent=2))
    print("\nQuarantined Records:")
    for q in bundle["quarantined_records"]:
        rules = [v["rule_id"] for v in q["gate_result"]["violations"]]
        print(f"  - {q['employee_id']} ({q['display_name']}): rules={rules}, PII={q['gate_result']['pii_findings']}")

    print("\nFeature Skew Parity & Fairness Invariance:")
    for eid, parity in bundle["parity_checks"].items():
        fair = bundle["fairness_checks"][eid]["fairness_invariant"]
        leak_cnt = bundle["features"][eid]["leakage_blocked_count"]
        print(f"  - {eid}: offline==online={parity['parity_ok']} (max_diff={parity['max_abs_diff']}), fairness_invariant={fair}, leaks_blocked={leak_cnt}")

    print("\nGenerated Plans (Active after Schedule Disruption Events):")
    for eid in ["EMP-101", "EMP-102", "EMP-103"]:
        plan = bundle["active_plans"][eid]
        print(f"  - {eid} [{plan['track']}] -> {plan['plan_id']} v{plan['plan_version']} | {len(plan['modules'])} modules | status={plan['human_approval_status']}")
        if plan.get("timeline_diff"):
            diff = plan["timeline_diff"]
            shifted = [m for m in diff["module_diffs"] if m["shifted"]]
            print(f"    Disruption {diff['event_id']} ({diff['old_base_weekly_hours']}h -> {diff['new_weekly_hours_in_affected_weeks']}h): {len(shifted)} modules shifted in {diff['latency_ms']} ms (prereq_preserved={diff['prerequisite_order_preserved']})")

    print("\nDrift Monitoring Alerts:", len(bundle["drift_report"]["alerts"]))
    for alert in bundle["drift_report"]["alerts"]:
        print(f"  - [{alert['severity']}] {alert['type']}: {alert['message']}")
    print("\nSaved full bundle to artifacts/sample_outputs.json")


if __name__ == "__main__":
    main()
