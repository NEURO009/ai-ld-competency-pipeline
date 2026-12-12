"""Strict Pydantic schemas across all 4 ingestion categories, plans, and schedule events."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


TrackType = Literal["onboarding", "promotion", "workstack_poc"]
ReviewerRole = Literal["manager", "sme_assessor"]
PersonaRole = Literal["employee", "manager", "ld_partner", "sme_assessor"]


class ImprovementArea(BaseModel):
    skill: str
    severity: Literal["critical", "moderate", "minor"] = "moderate"
    note: str = ""


class FeedbackSignal(BaseModel):
    source: str
    timestamp: str
    rating: float = Field(ge=0.0, le=5.0)
    positives: List[str] = Field(default_factory=list)
    improvement_areas: List[ImprovementArea] = Field(default_factory=list)
    narrative: str = ""


class EmployeeProfileInput(BaseModel):
    employee_id: str
    display_name: str
    track: TrackType
    target_jd_id: str
    jd_version: str
    as_of_timestamp: str
    consent_dpdp_granted: bool
    consent_purpose: str
    current_role: str
    current_stack: List[str] = Field(default_factory=list)
    verified_skills: List[str] = Field(default_factory=list)
    resume_summary: str
    project_delivery_history: List[str] = Field(default_factory=list)
    feedback_signals: List[FeedbackSignal] = Field(default_factory=list)
    schedule_feed_id: str


class JobDescriptionInput(BaseModel):
    jd_id: str
    jd_version: str
    effective_date: str
    status: Literal["ACTIVE", "DEPRECATED"]
    role_title: str
    department: str
    target_competency_bar: float = Field(ge=0.0, le=1.0)
    role_summary: str
    required_skills: List[str]
    competency_matrix: Dict[str, int] = Field(default_factory=dict)


class EvaluationTemplate(BaseModel):
    task_title: str
    deliverable_type: str
    rubric_criteria: List[str]
    pass_threshold: float
    scale_max: float = 5.0
    reviewer_role: ReviewerRole


class LearningModuleInput(BaseModel):
    module_id: str
    title: str
    domain: str
    tracks: List[TrackType]
    skills_covered: List[str]
    prerequisites: List[str] = Field(default_factory=list)
    duration_hours: float = Field(gt=0.0)
    difficulty: str
    summary: str
    evaluation_template: EvaluationTemplate


class HighLoadWindow(BaseModel):
    window_id: str
    label: str
    start_week: int = Field(ge=1)
    end_week: int = Field(ge=1)
    deduction_hours_per_week: float = Field(ge=0.0)


class ScheduleFeedInput(BaseModel):
    schedule_feed_id: str
    employee_id: str
    as_of_timestamp: str
    shift_type: str
    base_weekly_hours: float = Field(ge=0.0, le=40.0)
    approved_leave_days_next_30d: int = Field(ge=0)
    leave_reason_raw: Optional[str] = None
    high_load_windows: List[HighLoadWindow] = Field(default_factory=list)
    target_milestone_date: str
    planning_horizon_weeks: int = Field(ge=1, le=52)


class AdhocDocumentInput(BaseModel):
    doc_id: str
    employee_id: str
    doc_type: Literal["week1_unsaid_notes", "kt_meeting_transcript", "poc_assignment_brief"]
    title: str
    source_system: str
    author_role: str
    timestamp: str
    target_jd_id: str
    raw_text: str
    extracted_hints: Dict[str, Any] = Field(default_factory=dict)


class ScheduleDisruptionEvent(BaseModel):
    event_id: str
    employee_id: str
    event_type: str
    timestamp: str
    description: str
    affected_weeks: List[int]
    new_weekly_hours: float = Field(ge=0.0, le=40.0)
    milestone_shift_days: int = 0


class QualityViolation(BaseModel):
    rule_id: str
    severity: Literal["BLOCKING", "WARNING"]
    field: str
    message: str


class QualityGateResult(BaseModel):
    record_id: str
    category: str
    passed: bool
    action: Literal["PROMOTED_TO_SILVER", "QUARANTINED"]
    pii_findings: List[str] = Field(default_factory=list)
    violations: List[QualityViolation] = Field(default_factory=list)
    fallback_note: Optional[str] = None


class PlannedModuleItem(BaseModel):
    order_index: int
    module_id: str
    title: str
    skills_addressed: List[str]
    prerequisites: List[str]
    duration_hours: float
    assigned_week: int
    start_date: str
    end_date: str
    checkpoint_date: str
    rationale: str
    evaluation_criteria: EvaluationTemplate
    human_review_status: str = "PENDING_HUMAN_REVIEW"


class TrainingPlanArtifact(BaseModel):
    plan_id: str
    plan_version: int
    employee_id: str
    display_name: str
    track: TrackType
    target_jd_id: str
    dataset_version: str
    feature_def_version: str
    ruleset_version: str
    generated_at: str
    human_approval_required: bool = True
    human_approval_status: str = "DRAFT_AWAITING_MANAGER_AND_LD_APPROVAL"
    must_not_do_guardrail: str = (
        "AI-generated recommendation only. Never auto-approves promotions or fails probation."
    )
    feature_snapshot: Dict[str, Any]
    modules: List[PlannedModuleItem]
    timeline_diff: Optional[Dict[str, Any]] = None
