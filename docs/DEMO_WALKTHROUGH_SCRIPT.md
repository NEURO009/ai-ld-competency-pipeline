# Demo Walkthrough Script (<= 5 Minutes)

**Architecting AI Systems – Assignment I | Group 64**  
**Team Members:** Navneet Sharma (`2025AC05038`), Neelabh Sharma (`2025AC05304`), Prasanna Venkatesan Gopinathan (`2025AC05356`), Palla Jairam (`2025AD05086`), Nikhil Sharma (`2025AC05986`)

This walkthrough covers every item required by the Assignment I Demo Rubric:
1. **Quality Gates (Pass vs. Quarantine) & DPDP Privacy Scrubbing**
2. **Unified Feature Store (Zero Skew, Temporal Leakage Guard, Fairness Parity)**
3. **Personalized Plan & Evaluation Rubric Generation across Cases 1, 2, and 3 (plus RBAC & Human Sign-Off)**
4. **Live Work-Schedule Disruption Event Recalculating Timelines + Versioned Diff & Rollback**
5. **Versioning, Stage Lineage & Drift Monitoring**

---

## Option A: Automated Screen Recording (Already Generated)
Run the automated recorder script (uses the live FastAPI console + Brave/Chromium):
```bash
.venv/bin/python scripts/record_demo_video.py
```
The recorded video is saved to `artifacts/demo_walkthrough.webm`.

---

## Option B: Live Self-Narrated Recording (<= 4:30 min)
1. Start the server:
   ```bash
   .venv/bin/uvicorn src.api.app:app --host 127.0.0.1 --port 8000
   ```
2. Open `http://127.0.0.1:8000` in your browser and start macOS screen recording (`Cmd + Shift + 5`).

### Timed Narration Flow
- **0:00 – 0:45 | Tab 1 (Overview & CONOPS)**:
  - Click **Reset & Run Baseline (v1)**.
  - Point out the 4 KPI cards (Silver Verified=4, Quarantined=2, Reconciled Adhoc Docs=3), CONOPS Human-in-the-Loop guardrails (AI drafts, never auto-approves promotions or fails probation), and DuckDB OLAP Fairness Parity table.
- **0:45 – 1:45 | Tab 2 (Quality Gates & DPDP)**:
  - Show `EMP-101/102/103` promoted to Silver vs `EMP-BAD-999` & `EMP-BAD-998` quarantined.
  - Highlight Aadhaar/PAN/phone/email/medical leave masking + `QG-CONFLICT-008` (rating 4.9 vs severe outage narrative) + deprecated 2021 JD rejection.
  - Select **Malformed: Exposed Aadhaar/PAN + Feedback Conflict** in the Live Probe and click **Run Quality Gate Check** to prove real-time quarantine.
  - Scroll down to show Week-1 unsaid expectations (`ADHOC-W1-101`) & PoC brief (`ADHOC-POC-103`) reconciled with Bronze SHA-256 provenance.
- **1:45 – 2:30 | Tab 3 (Feature Store & Safeguards)**:
  - Show `Offline==Online (diff=0.0)` proving zero training-serving skew via shared `transforms.py`.
  - Point out `EMP-LEAK-901` (`Blocked 1 future label`) proving temporal leakage prevention, and `Fairness Guard (0.0 delta)` across rotational shifts & leave.
- **2:30 – 3:30 | Tab 4 (Plans, Evaluation Rubrics & RBAC)**:
  - Inspect **Case 1 (`EMP-101`)**, **Case 2 (`EMP-102`)**, and **Case 3 (`EMP-103`)**.
  - Toggle **RBAC Persona View** from `L&D Partner` (redacted feedback) to `Manager` (full interview/appraisal notes).
  - Show prerequisite DAG order, practical evaluation deliverables, rubric criteria, numeric pass bar, and SME/Manager reviewer role. Click **Sign Off / Approve Plan (Manager)**.
- **3:30 – 4:30 | Tab 5 & Tab 6 (Live Schedule Recalculation, Rollback & Drift)**:
  - On **Tab 5**, select `EMP-101`, `RELEASE_CRUNCH`, Weeks `2,3`, New Weekly Hrs `1.5`, and click **Trigger Schedule Disruption Event**.
  - Show sub-millisecond recalculation (`< 1 ms`), `v1 -> v2` timeline diff, shifted checkpoints (`+14d`), and `Prerequisite DAG Preserved: true`.
  - Click **Rollback Active Plan to v1** to demonstrate versioned recovery.
  - Switch briefly to **Tab 6** to show `version_registry`, RBAC audit log, and PSI/Concept Drift alerts.
