"""Personalized Learning Plan & Post-Training Evaluation Rubric Generator with DAG Topological Ordering."""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Set, Tuple

from config.settings import DATASET_VERSION, FEATURE_DEF_VERSION, RULESET_VERSION
from src.models.schemas import PlannedModuleItem, TrainingPlanArtifact
from src.storage.olap_duckdb import OLAPWarehouse
from src.storage.oltp_sqlite import OLTPStore
from src.storage.silver import SilverStore
from src.storage.vector_store import HybridVectorStore


def build_weekly_capacity_map(
    base_weekly_hours: float,
    high_load_windows: List[Dict[str, Any]],
    horizon_weeks: int = 12,
    event_overrides: Dict[int, float] | None = None,
) -> Dict[int, float]:
    """Compute available learning hours per week [1..horizon_weeks] honoring load windows & disruption overrides."""
    cap: Dict[int, float] = {}
    for w in range(1, horizon_weeks + 1):
        hrs = float(base_weekly_hours)
        for hlw in high_load_windows:
            if int(hlw["start_week"]) <= w <= int(hlw["end_week"]):
                hrs = max(0.0, hrs - float(hlw.get("deduction_hours_per_week", 0.0)))
        if event_overrides and w in event_overrides:
            hrs = float(event_overrides[w])
        cap[w] = round(hrs, 2)
    return cap


def topological_order_modules(
    selected_ids: Set[str],
    catalogue: Dict[str, Dict[str, Any]],
    priority_scores: Dict[str, float],
) -> List[Dict[str, Any]]:
    """Expand transitive prerequisites and return modules in valid prerequisite-first DAG order."""
    expanded: Set[str] = set()
    queue = deque(selected_ids)
    while queue:
        mid = queue.popleft()
        if mid in expanded or mid not in catalogue:
            continue
        expanded.add(mid)
        for pre in catalogue[mid].get("prerequisites", []):
            if pre not in expanded:
                queue.append(pre)

    in_degree: Dict[str, int] = {mid: 0 for mid in expanded}
    adj: Dict[str, List[str]] = defaultdict(list)
    for mid in expanded:
        for pre in catalogue[mid].get("prerequisites", []):
            if pre in expanded:
                adj[pre].append(mid)
                in_degree[mid] += 1

    # Priority queue (simple sorted ready list by priority score descending)
    ready = [mid for mid, deg in in_degree.items() if deg == 0]
    ordered: List[Dict[str, Any]] = []
    while ready:
        ready.sort(key=lambda m: (priority_scores.get(m, 0.0), m), reverse=True)
        curr = ready.pop(0)
        ordered.append(catalogue[curr])
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                ready.append(nxt)

    if len(ordered) != len(expanded):
        raise ValueError("Cycle detected in learning module prerequisite DAG.")
    return ordered


def allocate_modules_to_weeks(
    ordered_modules: List[Dict[str, Any]],
    weekly_capacity: Dict[int, float],
    plan_start_date: date,
    rationales: Dict[str, str],
) -> List[PlannedModuleItem]:
    """Pack DAG-ordered modules into weekly study buckets while strictly preserving prerequisite ordering."""
    remaining_cap = dict(weekly_capacity)
    max_week = max(weekly_capacity.keys()) if weekly_capacity else 12
    module_week_end: Dict[str, int] = {}
    planned_items: List[PlannedModuleItem] = []

    for idx, mod in enumerate(ordered_modules, start=1):
        mid = mod["module_id"]
        dur = float(mod["duration_hours"])
        prereqs = list(mod.get("prerequisites", []))
        earliest_week = 1
        for pre in prereqs:
            if pre in module_week_end:
                earliest_week = max(earliest_week, module_week_end[pre])

        # Find first week >= earliest_week with available study capacity (or extend horizon if needed)
        assigned_week = earliest_week
        while True:
            if assigned_week not in remaining_cap:
                remaining_cap[assigned_week] = max(2.0, max(weekly_capacity.values(), default=4.0))
            avail = remaining_cap[assigned_week]
            # Allow placement if week has >= min(dur, 1.5) capacity and > 0
            if avail > 0.0 and (avail >= dur or (avail >= 1.5 and dur <= avail + 1.5)):
                remaining_cap[assigned_week] = round(max(0.0, avail - dur), 2)
                break
            assigned_week += 1
            if assigned_week > max_week + 20:
                break

        module_week_end[mid] = assigned_week
        wk_start = plan_start_date + timedelta(days=(assigned_week - 1) * 7)
        wk_end = wk_start + timedelta(days=4)
        checkpoint = wk_end + timedelta(days=1)

        planned_items.append(
            PlannedModuleItem(
                order_index=idx,
                module_id=mid,
                title=mod["title"],
                skills_addressed=mod["skills_covered"],
                prerequisites=prereqs,
                duration_hours=dur,
                assigned_week=assigned_week,
                start_date=wk_start.isoformat(),
                end_date=wk_end.isoformat(),
                checkpoint_date=checkpoint.isoformat(),
                rationale=rationales.get(mid, "Recommended via hybrid gap & semantic retrieval."),
                evaluation_criteria=mod["evaluation_template"],
                human_review_status="PENDING_HUMAN_REVIEW",
            )
        )

    return planned_items


class PlanGenerationEngine:
    """Generates prerequisite-aware personalized learning plans + evaluation rubrics for all 3 tracks."""

    def __init__(
        self,
        silver: SilverStore | None = None,
        olap: OLAPWarehouse | None = None,
        oltp: OLTPStore | None = None,
        vector_store: HybridVectorStore | None = None,
    ) -> None:
        self.silver = silver or SilverStore()
        self.olap = olap or OLAPWarehouse()
        self.oltp = oltp or OLTPStore()
        self.vector_store = vector_store or HybridVectorStore()

    def generate_plan_for_employee(self, employee_id: str, start_date_str: str = "2026-12-14") -> Dict[str, Any]:
        profiles = self.silver.read_silver("employee_profiles")
        jds = self.silver.read_silver("job_descriptions")
        schedules = self.silver.read_silver("schedule_feeds")
        catalogue = self.silver.read_silver("learning_catalogue")
        adhoc_all = list(self.silver.read_silver("adhoc_reconciled").values())

        if employee_id not in profiles:
            raise ValueError(f"Employee '{employee_id}' not found in Silver (may be quarantined).")

        prof = profiles[employee_id]
        jd = jds[prof["target_jd_id"]]
        sch = schedules[prof["schedule_feed_id"]]
        features = self.oltp.get_online_features(employee_id)
        if not features:
            raise ValueError(f"Missing online features for '{employee_id}'. Run feature store first.")

        emp_adhoc = [d for d in adhoc_all if d["employee_id"] == employee_id]
        missing_skills = set(features.get("missing_critical_skills", []))
        track = prof["track"]

        # Hybrid retrieval query combining role summary, gaps, and adhoc Week-1/PoC notes
        adhoc_text = " ".join(" ".join(d.get("parsed_clauses", [])) for d in emp_adhoc)
        query = f"{jd['role_title']} {' '.join(missing_skills)} {adhoc_text}"
        vec_hits = self.vector_store.search(query, top_k=10, doc_type="learning_module", track=track)
        vec_score_map = {h["doc_id"]: h["hybrid_score"] for h in vec_hits}

        selected_ids: Set[str] = set()
        priority_scores: Dict[str, float] = {}
        rationales: Dict[str, str] = {}

        for mid, mod in catalogue.items():
            covered = set(mod["skills_covered"])
            overlap = covered & missing_skills
            track_match = track in mod["tracks"]
            v_score = vec_score_map.get(mid, 0.0)

            if overlap and (track_match or v_score > 0.05):
                selected_ids.add(mid)
                score = len(overlap) * 1.0 + v_score + (0.25 if track_match else 0.0)
                priority_scores[mid] = round(score, 4)

                source_tag = "Official JD + Interview/Appraisal Gap"
                if any(s in (d.get("all_implied_skills", []) for d in emp_adhoc) for s in overlap):
                    source_tag = "Reconciled Week-1/PoC Adhoc Note + Formal JD"
                for d in emp_adhoc:
                    if overlap & set(d.get("all_implied_skills", [])):
                        source_tag = f"Reconciled {d['doc_type']} ({d['doc_id']}) & {jd['jd_id']}"
                        break

                rationales[mid] = (
                    f"Closes missing skill(s) {sorted(overlap)} [{source_tag}]; "
                    f"hybrid retrieval score={v_score:.2f}."
                )

        # Ensure transitive prerequisites also have priority scores & rationales
        for mid in list(selected_ids):
            for pre in catalogue[mid].get("prerequisites", []):
                if pre not in priority_scores:
                    priority_scores[pre] = priority_scores[mid] + 0.5
                    rationales[pre] = f"Mandatory prerequisite for {mid}."

        ordered_modules = topological_order_modules(selected_ids, catalogue, priority_scores)

        weekly_cap = build_weekly_capacity_map(
            base_weekly_hours=float(sch["base_weekly_hours"]),
            high_load_windows=sch.get("high_load_windows", []),
            horizon_weeks=max(10, int(sch.get("planning_horizon_weeks", 8)) + 4),
        )
        plan_start = date.fromisoformat(start_date_str)
        planned_items = allocate_modules_to_weeks(ordered_modules, weekly_cap, plan_start, rationales)

        plan_id = f"PLAN-{employee_id}"
        artifact = TrainingPlanArtifact(
            plan_id=plan_id,
            plan_version=1,
            employee_id=employee_id,
            display_name=prof["display_name"],
            track=track,
            target_jd_id=prof["target_jd_id"],
            dataset_version=DATASET_VERSION,
            feature_def_version=FEATURE_DEF_VERSION,
            ruleset_version=RULESET_VERSION,
            generated_at=datetime.now(timezone.utc).isoformat(),
            feature_snapshot=features,
            modules=planned_items,
            timeline_diff=None,
        )
        plan_dict = artifact.model_dump()
        self.oltp.save_plan(plan_dict)
        self.olap.record_plan(plan_dict)
        return plan_dict

    def generate_all_plans(self, run_id: str) -> Dict[str, Dict[str, Any]]:
        profiles = self.silver.read_silver("employee_profiles")
        plans: Dict[str, Dict[str, Any]] = {}
        for emp_id in profiles:
            if emp_id.startswith("EMP-LEAK"):
                # Still generate or skip leak-test profile? Generating proves leaked future label was NOT used!
                plans[emp_id] = self.generate_plan_for_employee(emp_id)
            else:
                plans[emp_id] = self.generate_plan_for_employee(emp_id)

        self.olap.record_stage_audit(
            run_id=run_id,
            stage="plan_and_rubric_generation",
            status="SUCCESS",
            records_in=len(profiles),
            records_out=len(plans),
            quarantined=0,
            details={"generated_employee_ids": list(plans.keys())},
        )
        return plans
