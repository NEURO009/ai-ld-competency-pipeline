"""Generate high-DPI architecture, feature comparison, and dynamic schedule shift diagrams for the PDF report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import ARTIFACTS_DIR, DIAGRAMS_DIR


def draw_architecture_diagram(out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(13, 7.2), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    ax.text(
        50, 57.5,
        "End-to-End Enterprise L&D Data, Feature & Dynamic Scheduling Architecture",
        ha="center", va="center", fontsize=14, fontweight="bold", color="#0f172a",
    )

    def box(x, y, w, h, title, body, fc="#eff6ff", ec="#2563eb", title_c="#1e3a8a"):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.0",
            facecolor=fc, edgecolor=ec, linewidth=1.5,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 2.0, title, ha="center", va="top", fontsize=9.2, fontweight="bold", color=title_c)
        ax.text(x + w / 2, y + h / 2 - 1.0, body, ha="center", va="center", fontsize=7.6, color="#1e293b")

    def arrow(x1, y1, x2, y2, color="#475569"):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4))

    # Column 1: 4 Ingestion Sources
    box(2, 43, 18, 9, "1. Profiles & JDs", "Resumes, JDs,\nAppraisals, 360,\nInterview Feedback", "#f0fdf4", "#16a34a", "#14532d")
    box(2, 31, 18, 9, "2. Learning & Rubrics", "14 Modules, DAG\nPrerequisites, Eval\nRubric Templates", "#f0fdf4", "#16a34a", "#14532d")
    box(2, 19, 18, 9, "3. Schedule Signals", "HRMS Leave, Shifts,\nHigh-Load Crunch,\nPoC Milestones", "#f0fdf4", "#16a34a", "#14532d")
    box(2, 7, 18, 9, "4. Adhoc Docs", "Week-1 Unsaid Notes,\nKT Transcripts,\nPoC Briefs", "#f0fdf4", "#16a34a", "#14532d")

    # Column 2: Bronze + Quality Gates
    box(24, 24, 15, 25, "BRONZE LAYER\n(Raw Immutable)", "Append-only JSONL\nSHA-256 Hash\nExponential Backoff\nSource Provenance", "#fef3c7", "#d97706", "#78350f")
    box(24, 6, 15, 14, "DPDP Vault &\nQUARANTINE", "Aadhaar/PAN/Medical\nMasking, Stale JD,\nFeedback Conflicts", "#fee2e2", "#dc2626", "#7f1d1d")

    # Column 3: Silver + Multi-Store
    box(43, 35, 16, 17, "SILVER LAYER", "Validated, Scrubbed\n& Reconciled\nAdhoc + Formal JD\nRBAC Projections", "#e0f2fe", "#0284c7", "#0c4a6e")
    box(43, 19, 16, 13, "VECTOR STORE\n(Hybrid TF-IDF+BM25)", "JDs, Rubrics &\nReconciled KT Docs\nwith Provenance", "#ede9fe", "#7c3aed", "#4c1d95")
    box(43, 4, 16, 12, "OLAP WAREHOUSE\n(DuckDB)", "Star Schema, Cohort\nFairness Parity &\nDrift Telemetry", "#ecfeff", "#0891b2", "#164e63")

    # Column 4: Unified Feature Store & Engine
    box(63, 32, 16, 20, "UNIFIED FEATURE\nSTORE (fs-v2.1.0)", "Shared transforms.py\nOffline == Online (0 skew)\nPoint-in-Time Leakage\n& Fairness Guards", "#eff6ff", "#2563eb", "#1e3a8a")
    box(63, 10, 16, 18, "OLTP STORE\n(SQLite)", "Low-Latency Online\nFeatures, Active Plans,\nVersioned Diffs,\nRBAC Audit Log", "#f1f5f9", "#475569", "#0f172a")

    # Column 5: Decision, Dynamic Scheduler, HITL
    box(83, 35, 15, 17, "PLAN & RUBRIC\nENGINE", "DAG Topo-Sort\nOnboarding/Promo/PoC\nSME Rubric & Threshold", "#dcfce7", "#15803d", "#14532d")
    box(83, 19, 15, 13, "EVENT-DRIVEN\nSCHEDULER", "Live Crunch/Leave\n<1ms Recalc + Diff\nRollback v2 -> v1", "#ffedd5", "#ea580c", "#7c2d12")
    box(83, 4, 15, 12, "HUMAN-IN-LOOP &\nDRIFT MONITOR", "Manager/SME Sign-Off\nPSI / Slippage Alerts\nNever Auto-Promotes", "#fce7f3", "#db2777", "#831843")

    # Arrows
    for y in (47, 35, 23, 11):
        arrow(20.5, y, 23.5, 36 if y > 20 else 30)
    arrow(31.5, 23.5, 31.5, 20.8, "#dc2626")
    arrow(39.5, 42, 42.5, 43)
    arrow(51, 34.5, 51, 32.8)
    arrow(51, 18.5, 51, 16.8)
    arrow(59.5, 43, 62.5, 43)
    arrow(59.5, 25, 82.5, 42)
    arrow(71, 31.5, 71, 28.8)
    arrow(79.5, 43, 82.5, 43)
    arrow(90.5, 34.5, 90.5, 32.8)
    arrow(90.5, 18.5, 90.5, 16.8)
    arrow(82.5, 24, 79.5, 20)

    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def draw_feature_comparison_chart(sample_outputs: dict, out_path: Path) -> None:
    employees = ["EMP-101", "EMP-102", "EMP-103"]
    labels = ["EMP-101\n(Onboarding)", "EMP-102\n(Promotion)", "EMP-103\n(GenAI PoC)"]
    metrics = [
        ("jd_skill_match_score", "JD Skill Match", "#2563eb"),
        ("week1_unsaid_delta_score", "Week-1 Unsaid Delta", "#0891b2"),
        ("promotion_readiness_gap", "Promotion Gap", "#7c3aed"),
        ("workstack_delta_score", "Work-Stack Delta", "#ea580c"),
        ("ramp_up_urgency_index", "Ramp-Up Urgency", "#dc2626"),
    ]

    x = np.arange(len(employees))
    width = 0.15
    fig, ax = plt.subplots(figsize=(10.5, 4.6), dpi=200)

    for idx, (key, title, color) in enumerate(metrics):
        vals = [sample_outputs["features"][eid][key] for eid in employees]
        bars = ax.bar(x + (idx - 2) * width, vals, width, label=title, color=color, alpha=0.9)
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width() / 2, h + 0.02, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5, fontweight="bold")
    ax.set_ylim(0, 1.26)
    ax.set_ylabel("Normalized Feature Value [0, 1]", fontsize=9.5)
    ax.set_title("Unified Feature Store Signals Across Employee Tracks (Zero Skew & Fairness-Protected)", fontsize=11.5, fontweight="bold")
    ax.legend(ncol=3, fontsize=8.3, loc="upper right")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def draw_schedule_shift_chart(sample_outputs: dict, out_path: Path) -> None:
    diffs = {d["employee_id"]: d for d in sample_outputs["schedule_diffs"]}
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), dpi=200)

    for ax, eid, title in [
        (axes[0], "EMP-101", "Case 1 (EMP-101): Release Crunch (6.0h -> 1.5h/wk in Wk 2-3)"),
        (axes[1], "EMP-103", "Case 3 (EMP-103): PoC Security Crunch (6.0h -> 2.0h/wk in Wk 2)"),
    ]:
        mod_diffs = diffs[eid]["module_diffs"]
        y_pos = np.arange(len(mod_diffs))
        old_w = [m["old_week"] for m in mod_diffs]
        new_w = [m["new_week"] for m in mod_diffs]
        names = [m["module_id"] for m in mod_diffs]

        ax.barh(y_pos + 0.18, old_w, height=0.32, color="#64748b", label="Baseline Plan (v1)")
        ax.barh(y_pos - 0.18, new_w, height=0.32, color="#f59e0b", label="Recalculated Plan (v2)")
        ax.set_yticks(y_pos)
        ax.set_yticklabels(names, fontsize=8.5, fontweight="bold")
        ax.invert_yaxis()
        ax.set_xlabel("Assigned Target Week", fontsize=9)
        ax.set_title(title, fontsize=9.5, fontweight="bold")
        ax.set_xlim(0, max(max(old_w), max(new_w)) + 1.5)
        ax.grid(axis="x", linestyle="--", alpha=0.35)
        ax.legend(fontsize=8)

        for i, (ow, nw) in enumerate(zip(old_w, new_w)):
            if nw != ow:
                ax.text(nw + 0.1, i - 0.18, f"Wk {ow}->{nw}", va="center", fontsize=7.8, color="#b45309", fontweight="bold")

    plt.suptitle("Event-Driven Dynamic Schedule Recalculation (Prerequisite DAG Preserved)", fontsize=11.5, fontweight="bold")
    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    sample_outputs = json.loads((ARTIFACTS_DIR / "sample_outputs.json").read_text(encoding="utf-8"))
    draw_architecture_diagram(DIAGRAMS_DIR / "architecture_pipeline.png")
    draw_feature_comparison_chart(sample_outputs, DIAGRAMS_DIR / "feature_comparison.png")
    draw_schedule_shift_chart(sample_outputs, DIAGRAMS_DIR / "schedule_recalculation.png")
    print("Generated 3 diagrams in", DIAGRAMS_DIR)


if __name__ == "__main__":
    main()
