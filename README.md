# Enterprise AI L&D Competency, Onboarding & Career Progression Pipeline

**Architecting AI Systems – Assignment I (Group 64)**  
End-to-End Governed Data & Feature Pipeline supporting New-Hire Onboarding (with Week-1 unsaid expectations), Internal Promotion & Role Growth, and Rapid Work-Stack / PoC Shifts.

### Group 64 — Team Members

| Member Name | Student ID |
|---|---|
| Navneet Sharma | `2025AC05038` |
| Neelabh Sharma | `2025AC05304` |
| Prasanna Venkatesan Gopinathan | `2025AC05356` |
| Palla Jairam | `2025AD05086` |
| Nikhil Sharma | `2025AC05986` |

---

## Architecture Overview

1. **Multi-Source Ingestion (4 Categories)** (`src/ingestion/pipeline.py`, `src/ingestion/adhoc_reconciler.py`)
   - **Employee & Role Profiles**: Resumes, official JDs & competency matrices, interview/appraisal/360 feedback.
   - **Learning & Rubric Catalogues**: 14 modular courses with prerequisite DAGs and practical evaluation rubric templates.
   - **Schedule & Workload Signals**: HRMS leave, rotational shifts, high-load sprint/release windows, PoC deadlines.
   - **Adhoc Unstructured Documents**: Week-1 unsaid expectation notes, KT transcripts, and PoC briefs reconciled against formal JDs with Bronze provenance.
2. **Multi-Layer Storage Architecture** (`src/storage/`)
   - **Bronze (`bronze.py`)**: Immutable append-only JSONL with SHA-256 content hashes and idempotency.
   - **Silver & Quarantine (`silver.py`)**: Schema-validated, DPDP-masked records vs isolated failing inputs.
   - **OLAP Warehouse (`olap_duckdb.py`)**: DuckDB star schema (`dim_employees_masked`, `fact_feature_snapshots`, `fact_plans`, `fact_schedule_events`, `fact_pipeline_audit`).
   - **Vector / Document Store (`vector_store.py`)**: Hybrid TF-IDF + BM25 index over JDs, rubrics, and reconciled adhoc docs.
   - **OLTP Operational Store (`oltp_sqlite.py`)**: SQLite low-latency online feature cache, active plans, `v1 -> v2` timeline diffs, version registry, and RBAC audit logs.
3. **Quality Gates & India DPDP Act 2023 Governance** (`src/quality/`)
   - Automated checks for Pydantic schema validity, DPDP consent/purpose, JD version freshness, schedule feed presence, feedback rating-vs-narrative conflicts, and Aadhaar/PAN/phone/email/medical-text masking.
   - Least-privilege RBAC projections across `employee`, `manager`, `ld_partner`, and `sme_assessor`.
4. **Unified Feature Store with Safeguards** (`src/features/`)
   - Single shared pure-Python transformation module (`transforms.py`) executed identically by DuckDB offline backfill and SQLite online serving (`max_abs_diff = 0.0`).
   - Point-in-time `decision_cutoff_ts` guard blocking future post-training outcome leakage (`EMP-LEAK-901`).
   - Counterfactual fairness parity ensuring rotational shifts and approved leave produce `0.0` fitment penalty.
5. **Plan, Evaluation Rubric & Event-Driven Schedule Engine** (`src/engine/`)
   - Hybrid retrieval + Kahn's topological DAG sort generating prerequisite-ordered roadmaps and SME/Manager evaluation rubrics.
   - Real-time schedule recalculation (`< 1 ms`) on crunch/leave/PoC events with versioned diffs and 1-click rollback.
6. **Orchestration & Drift Monitoring** (`src/orchestrator/`, `src/monitoring/`)
   - Stage-level JSONL execution logs, PSI data drift, rubric pass-rate concept drift, schedule slippage, and unseen PoC tech-stack alerts.

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Run End-to-End Pipeline CLI Demo & Generate Artifacts
python scripts/run_e2e_demo.py

# 2. Run Automated Verification Tests
pytest -v

# 3. Generate Diagrams & Architecture Report PDF
python scripts/generate_diagrams.py
python scripts/generate_report_pdf.py

# 4. Launch Interactive Web Console & REST API
uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

---

## Key Repository Artifacts

- `artifacts/Architecture_and_Pipeline_Report.pdf` — Full Architecture, CONOPS, DPDP Controls, Feature Catalog, Sample Outputs & Drift Report.
- `artifacts/sample_outputs.json` — Complete serialized outputs for Cases 1–4 and schedule disruption diffs.
- `docs/DEMO_WALKTHROUGH_SCRIPT.md` — Timed `<= 5 min` demo walkthrough guide.
- `tests/test_pipeline.py` — End-to-end automated pytest suite covering all rubric gates.
