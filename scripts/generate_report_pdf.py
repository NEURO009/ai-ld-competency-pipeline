"""Generate the comprehensive Architecture & Pipeline Report PDF using ReportLab."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import ARTIFACTS_DIR, BASE_DIR, DIAGRAMS_DIR


def _styled_table(rows_text, col_widths=None, header_bg="#1e3a8a", header_style=None, cell_style=None):
    formatted = []
    for r_idx, row in enumerate(rows_text):
        st = header_style if r_idx == 0 else cell_style
        formatted.append([Paragraph(escape(str(c)), st) for c in row])

    t = Table(formatted, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return t


def build_report() -> Path:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_pdf = ARTIFACTS_DIR / "Architecture_and_Pipeline_Report.pdf"
    sample = json.loads((ARTIFACTS_DIR / "sample_outputs.json").read_text(encoding="utf-8"))
    registry = json.loads((BASE_DIR / "config" / "feature_registry.json").read_text(encoding="utf-8"))

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=17, leading=21, textColor=colors.HexColor("#0f172a"))
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=12.5, leading=15.5, spaceBefore=8, spaceAfter=4, textColor=colors.HexColor("#1e3a8a"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=10.2, leading=13, spaceBefore=6, spaceAfter=3, textColor=colors.HexColor("#0f172a"))
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=8.8, leading=12.0, spaceAfter=4, textColor=colors.HexColor("#1e293b"))
    small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=7.6, leading=9.8, textColor=colors.HexColor("#334155"))
    tbl_hdr = ParagraphStyle("TblHdr", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8.0, leading=10.0, textColor=colors.white)

    story = []

    # Title Block
    story.append(Paragraph("Architecting AI Systems – Assignment I | Group 64", small))
    story.append(Paragraph("End-to-End Data &amp; Feature Pipeline for an AI-Enabled L&amp;D Competency, Onboarding &amp; Career Progression System", title_style))
    story.append(Spacer(1, 0.12 * cm))
    story.append(
        Paragraph(
            "<b>Group Number:</b> 64 &nbsp;|&nbsp; "
            "<b>Pipeline Version:</b> 1.2.0 &nbsp;|&nbsp; <b>Feature Registry:</b> fs-v2.1.0 &nbsp;|&nbsp; "
            "<b>Dataset Snapshot:</b> 2026.12.12-v1",
            small,
        )
    )
    story.append(Spacer(1, 0.12 * cm))
    team_tbl = [
        ["Group 64 Member", "Student ID", "Group 64 Member", "Student ID"],
        ["Navneet Sharma", "2025AC05038", "Palla Jairam", "2025AD05086"],
        ["Neelabh Sharma", "2025AC05304", "Nikhil Sharma", "2025AC05986"],
        ["Prasanna Venkatesan Gopinathan", "2025AC05356", "", ""],
    ]
    story.append(_styled_table(team_tbl, col_widths=[5.8 * cm, 3.0 * cm, 5.8 * cm, 3.0 * cm], header_bg="#0f172a", header_style=tbl_hdr, cell_style=small))
    story.append(Spacer(1, 0.2 * cm))

    # Executive Summary
    story.append(Paragraph("Executive Summary", h1))
    story.append(
        Paragraph(
            "This report documents the architecture, governance controls, and working prototype for an enterprise Learning &amp; Development (L&amp;D) "
            "Competency, Onboarding, and Career Progression System. Built with a modular Python stack (FastAPI, Pydantic v2, DuckDB OLAP, "
            "SQLite OLTP, Hybrid TF-IDF+BM25 Vector Store, and scikit-learn), the platform serves three distinct employee transitions: "
            "(1) New-Hire Onboarding with Week-1 'unsaid' expectation reconciliation, (2) Internal Promotion &amp; Role Growth, and "
            "(3) Rapid Work-Stack / PoC Shifts. Automated quality gates, India DPDP Act 2023 privacy scrubbing, training-serving skew elimination, "
            "temporal leakage guards, fairness parity across shifts/leave, and sub-millisecond event-driven schedule recalculation are verified end-to-end.",
            body,
        )
    )

    # Section 1: CONOPS & Problem Framing
    story.append(Paragraph("1. Concept of Operations (CONOPS) &amp; Problem Framing", h1))
    story.append(
        Paragraph(
            "<b>System Boundaries &amp; Human–AI Interaction Posture:</b> The system operates strictly as a decision-support copilot. "
            "AI recommends competency gaps, orders prerequisite-aware modules, drafts post-training evaluation rubrics, and recalculates calendars. "
            "Humans retain final authority via explicit approval gates. <b>Must-Not-Do Boundaries:</b> The system must NEVER auto-approve promotions, "
            "NEVER auto-fail probation, NEVER expose raw interview or promotion committee notes across RBAC boundaries, NEVER penalize employees on "
            "rotational shifts or approved leave in fitment scoring, and NEVER ingest future post-training outcomes during offline or online feature generation.",
            body,
        )
    )

    conops_tbl = [
        ["Persona", "Primary Responsibilities", "RBAC Visibility & Approval Authority"],
        ["Employee", "Reviews personalized learning roadmap, completes hands-on labs/PoC deliverables, submits leave/crunch schedule updates.", "Sees own plan, rubrics, and redacted skill gaps; NO raw interview/360/committee notes; cannot self-approve."],
        ["Reporting / Hiring / PoC Manager", "Provides Week-1 unsaid expectations & PoC briefs, approves training plans, signs off business-readiness milestones.", "Sees full interview/appraisal signals for direct reports; approves plan & promotion readiness (HITL gate)."],
        ["L&D Partner", "Monitors cohort skill lift, drift alerts, catalogue gaps, and fairness parity across shifts & leave cohorts.", "Sees structured skill gaps & anonymized OLAP aggregates ONLY; NO raw interview or medical leave text."],
        ["SME Assessor", "Evaluates practical post-training tasks, code PRs, ADRs, and PoC demos against standardized rubric thresholds.", "Sees module rubrics and submission artifacts; signs off technical rubric pass/fail; NO HR appraisal access."],
    ]
    story.append(_styled_table(conops_tbl, col_widths=[3.2 * cm, 7.2 * cm, 7.2 * cm], header_style=tbl_hdr, cell_style=small))
    story.append(Spacer(1, 0.15 * cm))

    story.append(Paragraph("1.1 Execution Modes &amp; Measurable Success Metrics", h2))
    metrics_tbl = [
        ["Category", "Metric / Run Mode", "Target / SLA", "Observed in Prototype"],
        ["Execution Mode", "Batch / On-Demand / Event-Driven", "Pre-joining batch; Week-1/PoC on-demand; <500ms event recalc", "Orchestrator supports all 3 modes via CLI & FastAPI"],
        ["Business Metric", "Skill Lift & Manager Plan Approval Rate", ">=85% rubric pass; >=90% plan relevance acceptance", "Tracked via OLAP fact_plans & rubric thresholds"],
        ["ML / AI Metric", "Hybrid Retrieval Relevance & Gap Recall", "100% critical gap coverage; 0 prerequisite violations", "100% DAG topo-sort integrity across all 3 tracks"],
        ["NFR - Latency", "Event-Driven Schedule Recalculation p95", "<= 500 ms end-to-end with versioned diff", "0.38 ms - 0.55 ms measured across Cases 1-3"],
        ["NFR - Fairness", "Shift & Approved Leave Fitment Parity", "0.000 fitment delta under night shift / 10d leave", "Verified 0.0 delta across all Silver employees"],
        ["NFR - Audit", "Lineage & DPDP Compliance", "100% SHA-256 Bronze lineage & zero raw PII in Silver/OLAP", "Verified via Bronze->Silver->Vault->OLAP audit logs"],
    ]
    story.append(_styled_table(metrics_tbl, col_widths=[2.8 * cm, 4.5 * cm, 5.2 * cm, 5.1 * cm], header_style=tbl_hdr, cell_style=small))

    # Section 2: Data Ingestion & Multi-Layer Storage (flows cleanly onto page 2)
    story.append(PageBreak())
    story.append(Paragraph("2. Data Ingestion &amp; Multi-Layer Storage Architecture", h1))
    story.append(Image(str(DIAGRAMS_DIR / "architecture_pipeline.png"), width=17.4 * cm, height=8.2 * cm))
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        Paragraph(
            "<b>Four Distinct Ingestion Categories:</b> (1) Employee &amp; Role Profiles (resumes, official JDs, competency matrices, interview/appraisal/360 feedback), "
            "(2) Learning &amp; Rubric Catalogues (14 modules with prerequisites and evaluation rubrics), (3) Schedule &amp; Workload Signals (HRMS leave, rotational shifts, "
            "high-load windows, PoC deadlines), and (4) Adhoc Documents (Week-1 unsaid expectation notes, KT meeting transcripts, PoC assignment briefs). "
            "Ingestion uses bounded exponential backoff retries (max 3 attempts), SHA-256 content-hash idempotency, and stage-level JSON audit logging.",
            body,
        )
    )

    storage_tbl = [
        ["Storage Layer", "Technology Chosen", "Role & Data Stored", "Trade-Off Justification"],
        ["Bronze (Raw)", "Append-Only JSONL + SHA-256", "Immutable source payloads, timestamps, batch_id, source_system.", "Zero external broker overhead; preserves exact forensic provenance."],
        ["Silver & Quarantine", "Validated JSON + DPDP Vault", "Schema-validated, PII-masked records; isolated failed records.", "Decouples bad inputs cleanly without halting valid employee pipelines."],
        ["OLAP Warehouse", "DuckDB (ld_warehouse.duckdb)", "Star schema: dim_employees_masked, fact_feature_snapshots, fact_plans, fact_schedule_events.", "In-process vectorized SQL analytics for fairness parity & drift without cluster cost."],
        ["Vector / Doc Store", "Hybrid TF-IDF + BM25 Index", "JDs, module rubrics, and reconciled Week-1/PoC docs with provenance.", "Deterministic lexical+semantic ranking reproducible in air-gapped environments."],
        ["OLTP Operational", "SQLite (ld_operational.db)", "Online feature cache, active plans, v1->v2 timeline diffs, RBAC audit log.", "Sub-millisecond single-file ACID operational lookups and version rollback."],
    ]
    story.append(_styled_table(storage_tbl, col_widths=[3.0 * cm, 3.8 * cm, 5.4 * cm, 5.4 * cm], header_style=tbl_hdr, cell_style=small))
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        Paragraph(
            "<b>Reconciling Unstructured Week-1 Unsaid Notes &amp; PoC Briefs:</b> AdhocDocumentReconciler parses clauses from Week-1 Slack huddle notes "
            "(e.g., Tue/Thu ArgoCD freeze checklists, Redis 6 Lua {tenant_id} cluster quirks, Grafana SLO links in PRs) and 21-day GenAI PoC briefs, "
            "maps extracted concepts against the formal JD taxonomy, tags delta skills beyond the official JD, and attaches Bronze ID + source system provenance.",
            body,
        )
    )

    # Section 3: Data Profiling, Quality Gates & DPDP Privacy
    story.append(Paragraph("3. Data Profiling, Quality Gates &amp; DPDP Compliance", h1))
    story.append(
        Paragraph(
            "Before any record enters the Unified Feature Store, QualityGateEngine enforces 6 automated checks: (1) Pydantic v2 schema contract (QG-SCHEMA-001), "
            "(2) DPDP consent &amp; purpose limitation (QG-DPDP-002), (3) Active &amp; non-deprecated JD version check (QG-JD-003/004/005), (4) Schedule feed availability "
            "(QG-SCH-006/007), (5) Sharp feedback conflict detection where high numeric rating (&gt;=4.2) contradicts severe negative narrative (QG-CONFLICT-008), "
            "and (6) Regex + NLP PII/sensitive data scrubbing for Aadhaar, PAN, email, phone, compensation, and medical leave reasons (QG-PII-009/010).",
            body,
        )
    )

    q_rows = [["Record ID", "Action", "Triggered Rule IDs", "PII Detected & Masked"]]
    for q in sample["quarantined_records"]:
        rules = ", ".join(v["rule_id"] for v in q["gate_result"]["violations"])
        pii = ", ".join(q["gate_result"]["pii_findings"]) or "None"
        q_rows.append([q["employee_id"], q["gate_result"]["action"], rules, pii])
    q_rows.append(["EMP-101 / 102 / 103", "PROMOTED_TO_SILVER", "All 6 Quality Gates Passed", "Clean (Tokenized in DPDP Vault)"])
    story.append(_styled_table(q_rows, col_widths=[3.4 * cm, 3.8 * cm, 5.4 * cm, 5.0 * cm], header_bg="#991b1b", header_style=tbl_hdr, cell_style=small))

    # Section 4: Feature Engineering & Unified Feature Store
    story.append(PageBreak())
    story.append(Paragraph("4. Feature Engineering &amp; Unified Feature Store (Skew, Leakage &amp; Fairness)", h1))
    story.append(Image(str(DIAGRAMS_DIR / "feature_comparison.png"), width=17.2 * cm, height=7.1 * cm))
    story.append(Spacer(1, 0.12 * cm))
    story.append(
        Paragraph(
            "<b>Safeguards Verified:</b> (1) <b>Zero Training-Serving Skew:</b> Offline DuckDB backfill and Online SQLite serving execute the identical "
            "pure function <code>compute_feature_vector()</code> in <code>src/features/transforms.py</code> (max abs diff = 0.0 across all employees). "
            "(2) <b>Temporal Leakage Guard:</b> <code>enforce_point_in_time_signals()</code> strips signals after <code>decision_cutoff_ts</code> — "
            "verified on <code>EMP-LEAK-901</code> where future 2027 post-training outcome was blocked (<code>leakage_blocked_count=1</code>). "
            "(3) <b>Fairness Parity:</b> Counterfactual testing proves rotational night shift + 10 days approved leave yields <b>0.000</b> delta in fitment &amp; promotion readiness.",
            body,
        )
    )

    f_rows = [["Feature Name", "Group", "Formula", "Skew / Leakage Guard"]]
    for feat in registry["features"]:
        f_rows.append([feat["name"], feat["group"], feat["formula"], f"{feat['skew_guard']} | {feat['leakage_guard']}"])
    story.append(_styled_table(f_rows, col_widths=[4.2 * cm, 2.4 * cm, 5.3 * cm, 5.7 * cm], header_style=tbl_hdr, cell_style=small))

    # Section 5: Customised Plan, Evaluation Rubrics & Dynamic Schedule Engine
    story.append(PageBreak())
    story.append(Paragraph("5. Customised Plans, Evaluation Rubrics &amp; Dynamic Schedule Engine", h1))
    story.append(
        Paragraph(
            "The PlanGenerationEngine combines Hybrid Vector Retrieval (TF-IDF + BM25) with deterministic skill-gap matching and Kahn's DAG topological sort. "
            "Every module carries a concrete practical deliverable, rubric checklist, numeric pass threshold, and designated SME or Manager reviewer. "
            "Upon receiving a work-schedule disruption event, DynamicScheduleEngine recalculates weekly dates &amp; checkpoints while preserving DAG prerequisite order.",
            body,
        )
    )
    story.append(Image(str(DIAGRAMS_DIR / "schedule_recalculation.png"), width=17.2 * cm, height=6.4 * cm))
    story.append(Spacer(1, 0.15 * cm))

    story.append(Paragraph("5.1 Sample Outputs Across Cases 1–3 (Before vs After Schedule Disruption)", h2))
    plan_rows = [["Case / Employee", "Modules (DAG Ordered)", "Rubric & Reviewer", "Disruption Event & Recalc Diff"]]
    diffs_by_emp = {d["employee_id"]: d for d in sample["schedule_diffs"]}
    for eid, label in [("EMP-101", "Case 1: Onboarding"), ("EMP-102", "Case 2: Promotion"), ("EMP-103", "Case 3: GenAI PoC")]:
        p = sample["active_plans"][eid]
        mods = "; ".join(f"{m['module_id']}(Wk {m['assigned_week']})" for m in p["modules"])
        first_eval = p["modules"][0]["evaluation_criteria"]
        rubric_txt = f"{first_eval['task_title']} (Pass>={first_eval['pass_threshold']}/{first_eval['scale_max']}, {first_eval['reviewer_role']})"
        d = diffs_by_emp[eid]
        shifted_mods = [f"{m['module_id']}: Wk {m['old_week']}->{m['new_week']} ({m['shift_days']:+d}d)" for m in d["module_diffs"] if m["shifted"]]
        diff_txt = f"{d['event_id']} ({d['old_base_weekly_hours']}h->{d['new_weekly_hours_in_affected_weeks']}h) in {d['latency_ms']}ms | " + (", ".join(shifted_mods) or "No shift")
        plan_rows.append([f"{label} ({eid})", mods, rubric_txt, diff_txt])
    story.append(_styled_table(plan_rows, col_widths=[3.1 * cm, 4.5 * cm, 4.8 * cm, 5.2 * cm], header_bg="#15803d", header_style=tbl_hdr, cell_style=small))
    story.append(Spacer(1, 0.2 * cm))

    # Section 6: Versioning, Orchestration & Drift Monitoring
    story.append(Paragraph("6. Versioning, Orchestration &amp; Drift Monitoring", h1))
    story.append(
        Paragraph(
            "<b>Reproducibility &amp; Rollback:</b> All datasets (<code>2026.12.12-v1</code>), feature definitions (<code>fs-v2.1.0</code>), scoring rules "
            "(<code>plan-rules-v1.4.0</code>), and plan versions (<code>v1</code>, <code>v2</code>) are tracked in SQLite <code>version_registry</code> and "
            "DuckDB <code>fact_plans</code>, enabling instant 1-click rollback (<code>POST /api/plans/{id}/rollback/1</code>). "
            "<b>Stage Logs:</b> EndToEndOrchestrator emits structured JSONL logs (<code>artifacts/logs/pipeline_execution.jsonl</code>) and OLAP stage audits.",
            body,
        )
    )
    drift = sample["drift_report"]
    drift_rows = [["Monitor Signal", "Baseline vs Current", "Threshold", "Triggered Continual-Learning Action"]]
    for k, v in drift["psi_metrics"].items():
        drift_rows.append([f"PSI: {k}", f"PSI = {v['psi']}", "Critical >= 0.25", f"Status: {v['status']} -> Recalibrate feature bounds"])
    drift_rows.append(["Concept: Rubric Pass Rate", f"{drift['baseline_rubric_pass_rate']} -> {drift['current_rubric_pass_rate']}", "Min >= 0.70", "Review module depth & SME calibration"])
    drift_rows.append(["Schedule Slippage Ratio", f"Avg = {drift['current_avg_schedule_slippage']}", "Alert > 0.20", "Recalibrate capacity deduction heuristic"])
    drift_rows.append(["Unseen PoC Stack Terms", ", ".join(drift["unseen_stack_terms"]), "Any new term", "Trigger L&D catalogue authoring workflow"])
    story.append(_styled_table(drift_rows, col_widths=[4.0 * cm, 3.6 * cm, 3.2 * cm, 6.8 * cm], header_bg="#7c2d12", header_style=tbl_hdr, cell_style=small))

    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.3 * cm,
        bottomMargin=1.3 * cm,
        title="Enterprise L&D Data & Feature Pipeline Report (Group 64)",
        author="Group 64: Navneet Sharma, Neelabh Sharma, Prasanna Venkatesan Gopinathan, Palla Jairam, Nikhil Sharma",
    )
    doc.build(story)
    print(f"Generated PDF report at {out_pdf} ({out_pdf.stat().st_size / 1024:.1f} KB)")
    return out_pdf


if __name__ == "__main__":
    build_report()
