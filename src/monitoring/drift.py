"""Drift & Continual-Learning Monitor: PSI data drift, unseen stack shift, schedule slippage & rubric pass-rate alerts."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from config.settings import (
    PSI_CRITICAL_THRESHOLD,
    PSI_WARNING_THRESHOLD,
    RUBRIC_PASS_RATE_MIN,
    SLIPPAGE_RATIO_ALERT,
    SYNTHETIC_DIR,
)


def compute_psi(expected: List[float], actual: List[float], bins: int = 4) -> float:
    """Compute Population Stability Index (PSI) between baseline and current feature distributions."""
    if not expected or not actual:
        return 0.0
    exp_arr = np.asarray(expected, dtype=float)
    act_arr = np.asarray(actual, dtype=float)
    min_v = min(float(exp_arr.min()), float(act_arr.min()))
    max_v = max(float(exp_arr.max()), float(act_arr.max()))
    if abs(max_v - min_v) < 1e-9:
        return 0.0

    edges = np.linspace(min_v, max_v, bins + 1)
    exp_counts, _ = np.histogram(exp_arr, bins=edges)
    act_counts, _ = np.histogram(act_arr, bins=edges)

    eps = 1e-4
    exp_pct = np.maximum(exp_counts / max(1, len(exp_arr)), eps)
    act_pct = np.maximum(act_counts / max(1, len(act_arr)), eps)
    psi = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    return round(abs(psi), 4)


class DriftMonitor:
    """Detects feature data drift, concept drift (rubric/slippage), and unseen tech stacks."""

    def evaluate_drift(self, history_path: Path | None = None) -> Dict[str, Any]:
        path = history_path or (SYNTHETIC_DIR / "historical_outcomes.json")
        payload = json.loads(path.read_text(encoding="utf-8"))
        base = payload["baseline_records"]
        curr = payload["simulated_drift_batch"]

        monitored_cols = ["jd_skill_match_score", "workstack_delta_score", "weekly_available_hours"]
        psi_report: Dict[str, Any] = {}
        alerts: List[Dict[str, str]] = []

        for col in monitored_cols:
            psi_val = compute_psi([r[col] for r in base], [r[col] for r in curr])
            status = "OK"
            if psi_val >= PSI_CRITICAL_THRESHOLD:
                status = "CRITICAL_DRIFT"
                alerts.append(
                    {
                        "type": "DATA_DRIFT",
                        "severity": "CRITICAL",
                        "metric": col,
                        "message": f"PSI={psi_val} exceeds critical threshold ({PSI_CRITICAL_THRESHOLD}). Trigger feature recalibration.",
                    }
                )
            elif psi_val >= PSI_WARNING_THRESHOLD:
                status = "WARNING"
            psi_report[col] = {"psi": psi_val, "status": status}

        base_pass_rate = sum(r["rubric_pass"] for r in base) / max(1, len(base))
        curr_pass_rate = sum(r["rubric_pass"] for r in curr) / max(1, len(curr))
        avg_slippage = sum(r["schedule_slippage_ratio"] for r in curr) / max(1, len(curr))

        if curr_pass_rate < RUBRIC_PASS_RATE_MIN:
            alerts.append(
                {
                    "type": "CONCEPT_DRIFT_RUBRIC_PASS_DROP",
                    "severity": "CRITICAL",
                    "metric": "rubric_pass_rate",
                    "message": (
                        f"Rubric pass rate dropped from {base_pass_rate:.2f} to {curr_pass_rate:.2f} "
                        f"(< {RUBRIC_PASS_RATE_MIN}). Review module depth & rubric calibration."
                    ),
                }
            )

        if avg_slippage > SLIPPAGE_RATIO_ALERT:
            alerts.append(
                {
                    "type": "SCHEDULE_SLIPPAGE_DRIFT",
                    "severity": "WARNING",
                    "metric": "schedule_slippage_ratio",
                    "message": (
                        f"Average schedule slippage {avg_slippage:.2f} exceeds {SLIPPAGE_RATIO_ALERT}. "
                        "Trigger capacity-heuristic recalibration."
                    ),
                }
            )

        unseen_terms = sorted({t for r in curr for t in r.get("unseen_stack_terms", [])})
        if unseen_terms:
            alerts.append(
                {
                    "type": "NEW_TECH_STACK_DETECTED",
                    "severity": "WARNING",
                    "metric": "unseen_stack_terms",
                    "message": f"Unseen PoC/JD stack terms detected: {unseen_terms}. Trigger L&D catalogue authoring workflow.",
                }
            )

        return {
            "baseline_cohort": payload["baseline_cohort_name"],
            "baseline_count": len(base),
            "current_batch_count": len(curr),
            "psi_metrics": psi_report,
            "baseline_rubric_pass_rate": round(base_pass_rate, 3),
            "current_rubric_pass_rate": round(curr_pass_rate, 3),
            "current_avg_schedule_slippage": round(avg_slippage, 3),
            "unseen_stack_terms": unseen_terms,
            "alerts": alerts,
            "retraining_recommended": any(a["severity"] == "CRITICAL" for a in alerts),
        }
