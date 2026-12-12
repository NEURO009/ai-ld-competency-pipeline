"""Single-source-of-truth feature transformations shared by Offline (OLAP) and Online (OLTP) serving.

Guarantees zero training-serving skew, strict point-in-time leakage prevention, and fairness parity
across rotational shifts and approved leave.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config.settings import FEATURE_DEF_VERSION


SEVERITY_WEIGHTS = {
    "critical": 1.0,
    "moderate": 0.6,
    "minor": 0.3,
}

STACK_ALIASES = {
    "java17": "java",
    "spring_boot": "spring",
    "aws_ec2": "aws",
}


def _parse_iso(ts: str) -> datetime:
    cleaned = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _canonicalize_skill(skill: str) -> str:
    s = skill.strip().lower()
    return STACK_ALIASES.get(s, s)


def enforce_point_in_time_signals(
    feedback_signals: List[Dict[str, Any]],
    decision_cutoff_ts: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Leakage Guard: reject any signal occurring strictly after decision_cutoff_ts."""
    cutoff = _parse_iso(decision_cutoff_ts)
    valid: List[Dict[str, Any]] = []
    blocked: List[Dict[str, Any]] = []
    for sig in feedback_signals:
        sig_ts = _parse_iso(sig["timestamp"])
        if sig_ts <= cutoff:
            valid.append(sig)
        else:
            blocked.append(sig)
    return valid, blocked


def compute_semantic_similarity(text_a: str, text_b: str) -> float:
    """Deterministic TF-IDF cosine similarity over resume/summary and JD text."""
    if not text_a.strip() or not text_b.strip():
        return 0.0
    vec = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
    mat = vec.fit_transform([text_a, text_b])
    sim = float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
    return round(max(0.0, min(1.0, sim)), 4)


def compute_feature_vector(
    profile: Dict[str, Any],
    jd: Dict[str, Any],
    schedule: Dict[str, Any],
    adhoc_docs: List[Dict[str, Any]],
    decision_cutoff_ts: str | None = None,
) -> Dict[str, Any]:
    """Pure, deterministic feature computation invoked identically in offline batch and online serving."""
    cutoff_ts = decision_cutoff_ts or profile["as_of_timestamp"]

    # 1. Temporal Leakage Guard
    valid_feedback, blocked_leaks = enforce_point_in_time_signals(
        profile.get("feedback_signals", []),
        cutoff_ts,
    )

    # 2. Fitment & Gap Features (Strictly invariant to leave_days and shift_type!)
    req_skills = [_canonicalize_skill(s) for s in jd.get("required_skills", [])]
    emp_skills = {_canonicalize_skill(s) for s in profile.get("verified_skills", [])}
    current_stack = {_canonicalize_skill(s) for s in profile.get("current_stack", [])}

    matched = [s for s in req_skills if s in emp_skills]
    jd_skill_match_score = round(len(matched) / max(1, len(req_skills)), 4)

    semantic_resume_jd_sim = compute_semantic_similarity(
        profile.get("resume_summary", ""),
        f"{jd.get('role_title', '')} {jd.get('role_summary', '')}",
    )

    ratings = [float(sig["rating"]) for sig in valid_feedback]
    feedback_strength_score = round((sum(ratings) / len(ratings)) / 5.0, 4) if ratings else 0.5

    weighted_gaps = 0.0
    gap_skills_from_feedback: List[str] = []
    for sig in valid_feedback:
        for ia in sig.get("improvement_areas", []):
            sev = ia.get("severity", "moderate")
            weighted_gaps += SEVERITY_WEIGHTS.get(sev, 0.5)
            gap_skills_from_feedback.append(_canonicalize_skill(ia["skill"]))
    improvement_severity_score = round(min(1.0, weighted_gaps / 4.0), 4)

    # Unsaid Week-1 expectations & Adhoc KT/PoC delta
    unsaid_skills: List[str] = []
    for doc in adhoc_docs:
        doc_ts = _parse_iso(doc["provenance"]["timestamp"])
        if doc_ts <= _parse_iso(cutoff_ts):
            unsaid_skills.extend([_canonicalize_skill(s) for s in doc.get("all_implied_skills", [])])
    unsaid_set = set(unsaid_skills)
    unsaid_missing = unsaid_set - emp_skills
    week1_unsaid_delta_score = (
        round(len(unsaid_missing) / max(1, len(unsaid_set)), 4)
        if profile["track"] == "onboarding" and unsaid_set
        else 0.0
    )

    target_bar = float(jd.get("target_competency_bar", 0.78))
    readiness_composite = 0.6 * jd_skill_match_score + 0.4 * feedback_strength_score
    promotion_readiness_gap = round(max(0.0, target_bar - readiness_composite), 4)

    # Work-stack / PoC delta (target JD skills vs current stack)
    target_set = set(req_skills) | unsaid_set
    stack_union = emp_skills | current_stack
    missing_from_stack = sorted(target_set - stack_union)
    workstack_delta_score = round(len(missing_from_stack) / max(1, len(target_set)), 4)

    # Schedule & Capacity Features (Used ONLY for pacing/calendar scheduling)
    as_of_date = _parse_iso(cutoff_ts).date()
    milestone_date = datetime.fromisoformat(schedule["target_milestone_date"]).date()
    days_to_target_milestone = max(1, (milestone_date - as_of_date).days)

    ramp_up_urgency_index = round(
        min(
            1.0,
            (1.0 - jd_skill_match_score + 0.5 * workstack_delta_score) * (30.0 / max(7.0, float(days_to_target_milestone))),
        ),
        4,
    )

    base_hours = float(schedule.get("base_weekly_hours", 6.0))
    hlw_list = schedule.get("high_load_windows", [])
    avg_crunch_deduction = (
        sum(float(w.get("deduction_hours_per_week", 0.0)) for w in hlw_list) / max(1, int(schedule.get("planning_horizon_weeks", 6)))
    )
    leave_days = int(schedule.get("approved_leave_days_next_30d", 0))
    leave_deduction_per_week = (leave_days / 30.0) * (base_hours / 2.0)
    weekly_available_hours = round(max(0.5, base_hours - avg_crunch_deduction - leave_deduction_per_week), 2)

    horizon_weeks = max(1, int(schedule.get("planning_horizon_weeks", 6)))
    high_load_weeks = sum(max(1, int(w["end_week"]) - int(w["start_week"]) + 1) for w in hlw_list)
    high_load_window_ratio = round(min(1.0, high_load_weeks / horizon_weeks), 4)
    shift_adjusted_bandwidth_norm = round(min(1.0, weekly_available_hours / 8.0), 4)

    missing_critical_skills = sorted((set(req_skills) | unsaid_set | set(gap_skills_from_feedback)) - emp_skills)

    return {
        "employee_id": profile["employee_id"],
        "track": profile["track"],
        "as_of_timestamp": cutoff_ts,
        "feature_def_version": FEATURE_DEF_VERSION,
        "jd_skill_match_score": jd_skill_match_score,
        "semantic_resume_jd_sim": semantic_resume_jd_sim,
        "feedback_strength_score": feedback_strength_score,
        "improvement_severity_score": improvement_severity_score,
        "week1_unsaid_delta_score": week1_unsaid_delta_score,
        "promotion_readiness_gap": promotion_readiness_gap,
        "workstack_delta_score": workstack_delta_score,
        "ramp_up_urgency_index": ramp_up_urgency_index,
        "weekly_available_hours": weekly_available_hours,
        "high_load_window_ratio": high_load_window_ratio,
        "days_to_target_milestone": days_to_target_milestone,
        "shift_adjusted_bandwidth_norm": shift_adjusted_bandwidth_norm,
        "missing_critical_skills": missing_critical_skills,
        "leakage_blocked_count": len(blocked_leaks),
        "leakage_blocked_sources": [b.get("source", "unknown") for b in blocked_leaks],
    }
