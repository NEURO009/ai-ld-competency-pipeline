"""Event-Driven Dynamic Schedule Recalculation Engine with Prerequisite Preservation & Versioned Diffs."""

from __future__ import annotations

import copy
import time
from datetime import date, datetime, timezone
from typing import Any, Dict, List

from src.engine.planner import allocate_modules_to_weeks, build_weekly_capacity_map
from src.models.schemas import ScheduleDisruptionEvent
from src.storage.olap_duckdb import OLAPWarehouse
from src.storage.oltp_sqlite import OLTPStore
from src.storage.silver import SilverStore


class DynamicScheduleEngine:
    """Handles work-schedule disruption events in real time, shifting timelines and recording versioned diffs."""

    def __init__(
        self,
        silver: SilverStore | None = None,
        olap: OLAPWarehouse | None = None,
        oltp: OLTPStore | None = None,
    ) -> None:
        self.silver = silver or SilverStore()
        self.olap = olap or OLAPWarehouse()
        self.oltp = oltp or OLTPStore()

    def apply_disruption_event(
        self,
        event_payload: Dict[str, Any],
        plan_start_date: str = "2026-12-14",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        event = ScheduleDisruptionEvent.model_validate(event_payload)
        emp_id = event.employee_id

        current_plan = self.oltp.get_active_plan(emp_id)
        if not current_plan:
            raise ValueError(f"No active plan found for '{emp_id}'.")

        schedules = self.silver.read_silver("schedule_feeds")
        profiles = self.silver.read_silver("employee_profiles")
        catalogue = self.silver.read_silver("learning_catalogue")
        prof = profiles[emp_id]
        sch = schedules[prof["schedule_feed_id"]]

        # Build updated weekly capacity map with disruption event overrides
        overrides = {int(wk): float(event.new_weekly_hours) for wk in event.affected_weeks}
        horizon = max(14, int(sch.get("planning_horizon_weeks", 8)) + 6)
        new_weekly_cap = build_weekly_capacity_map(
            base_weekly_hours=float(sch["base_weekly_hours"]),
            high_load_windows=sch.get("high_load_windows", []),
            horizon_weeks=horizon,
            event_overrides=overrides,
        )

        # Preserve exact DAG-ordered modules and rationales from the active plan
        ordered_mods = [catalogue[m["module_id"]] for m in current_plan["modules"]]
        rationales = {m["module_id"]: m["rationale"] for m in current_plan["modules"]}

        new_items = allocate_modules_to_weeks(
            ordered_modules=ordered_mods,
            weekly_capacity=new_weekly_cap,
            plan_start_date=date.fromisoformat(plan_start_date),
            rationales=rationales,
        )

        # Verify prerequisite ordering invariant post-recalculation
        week_by_mod = {m.module_id: m.assigned_week for m in new_items}
        for m in new_items:
            for pre in m.prerequisites:
                if pre in week_by_mod and m.assigned_week < week_by_mod[pre]:
                    raise RuntimeError(f"Prerequisite invariant violated: {m.module_id} before {pre}")

        # Build module-level timeline diff
        old_by_id = {m["module_id"]: m for m in current_plan["modules"]}
        module_diffs: List[Dict[str, Any]] = []
        for item in new_items:
            old_m = old_by_id[item.module_id]
            old_chk = date.fromisoformat(old_m["checkpoint_date"])
            new_chk = date.fromisoformat(item.checkpoint_date)
            delta_days = (new_chk - old_chk).days
            module_diffs.append(
                {
                    "module_id": item.module_id,
                    "title": item.title,
                    "old_week": old_m["assigned_week"],
                    "new_week": item.assigned_week,
                    "old_checkpoint": old_m["checkpoint_date"],
                    "new_checkpoint": item.checkpoint_date,
                    "shift_days": delta_days,
                    "shifted": delta_days != 0 or old_m["assigned_week"] != item.assigned_week,
                }
            )

        old_version = int(current_plan["plan_version"])
        new_version = old_version + 1
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        diff_record = {
            "diff_id": f"DIFF-{current_plan['plan_id']}-v{old_version}-v{new_version}-{event.event_id}",
            "plan_id": current_plan["plan_id"],
            "employee_id": emp_id,
            "event_id": event.event_id,
            "event_type": event.event_type,
            "description": event.description,
            "from_version": old_version,
            "to_version": new_version,
            "old_base_weekly_hours": float(sch["base_weekly_hours"]),
            "new_weekly_hours_in_affected_weeks": float(event.new_weekly_hours),
            "affected_weeks": event.affected_weeks,
            "prerequisite_order_preserved": True,
            "latency_ms": latency_ms,
            "module_diffs": module_diffs,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }

        updated_plan = copy.deepcopy(current_plan)
        updated_plan["plan_version"] = new_version
        updated_plan["generated_at"] = datetime.now(timezone.utc).isoformat()
        updated_plan["modules"] = [m.model_dump() for m in new_items]
        updated_plan["timeline_diff"] = diff_record

        self.oltp.save_plan(updated_plan)
        self.oltp.save_timeline_diff(diff_record)
        self.olap.record_plan(updated_plan)
        self.olap.record_schedule_event(
            event_id=event.event_id,
            employee_id=emp_id,
            event_type=event.event_type,
            plan_id=updated_plan["plan_id"],
            from_version=old_version,
            to_version=new_version,
            old_hours=float(sch["base_weekly_hours"]),
            new_hours=float(event.new_weekly_hours),
            latency_ms=latency_ms,
        )

        return {"updated_plan": updated_plan, "timeline_diff": diff_record}
