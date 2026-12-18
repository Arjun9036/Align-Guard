# AlignGuard — Presentation & Demo Video Storyboard

## Case Study Narrative: "18-Month Enterprise Engagement & Month-8 Policy Drift"

* **Incoming Client:** **NovaPay Technologies** (*FinTech Payments*)
* **Engagement:** **NovaPay Real-Time Settlement Gateway** (**1 year 6 months / 18 months**)
* **Month 1 (Onboarding):** Client agrees to initial MSA + Project SOW `v1` policies (`Signed NDA`, `Background Check`, `SOC2 Training within 14d`, `MDM Device within 14d`). Recruiters screen applicants; Managers assign compliant staff (**Sophia Chen** / **Priya Nair**).
* **Month 8 (Policy Drift):** Client updates SOW policies mid-project—first sending an unsafe/ambiguous clause caught by the **AI Appropriateness Agent**, then issuing a valid `v2` update requiring **AWS SAA Certification within 21 days**. AlignGuard diffs `v1 -> v2`, re-evaluates all staffed personnel, puts impacted staff into timed remediation, sends personalized notices, and restores compliance via the **Evidence Vault** or **Waivers**.

---

## Pre-Recording Setup (Clean Reset)
```bash
# Terminal 1 — Backend (from the repo root; see README for first-time setup)
cd apps/api
rm -f alignguard.db            # Windows: del alignguard.db
uvicorn main:app --app-dir src --reload --port 8000

# Terminal 2 — Frontend
cd apps/web
npm run dev
```
* Open `http://localhost:3000` in full-screen browser (Role = `Admin`).

---

## Scene-by-Scene Video Recording Script (~3.5 Minutes)

### Scene 1 — The Problem & Command Center (`0:00 – 0:30`)
* **Screen:** Overview (`/`)
* **Visuals to highlight:** 6-Axis Compliance Radar, 4-Stage Live Pipeline, Engagement Health Rings.
* **Narration:**  
  *"In IT consulting and services, every client brings unique compliance rules—and over a 18-month engagement, those rules inevitably change. Meet AlignGuard: a hybrid deterministic rule engine paired with AI policy agents."*

---

### Scene 2 — Month 1: Incoming Client & Initial Policy Drafting (`0:30 – 1:15`)
* **Screen:** Click **Client Onboarding (`/onboard`)** in the sidebar.
* **Action:**
  1. Click **`Load 18-Month Demo Case (NovaPay)`** in the top-right header (populates **NovaPay Technologies**, **NovaPay Real-Time Settlement Gateway**, **18 months**, Layer 2 MSA, and Layer 3 Initial SOW statements).
  2. Point out the **Engagement Compliance Lifecycle** banner (`Month 1 Kickoff -> Month 8 Mid-Project Drift -> Month 18 Continuous`).
  3. Click **`Onboard Company & Initialize Project Policy`**.
* **Visuals to highlight:** Extracted rules (`NDA`, `Background Check`, `SOC2 Training`, `MDM Device`) and `ACTIVE` status badges.
* **Narration:**  
  *"NovaPay just signed an 18-month project with us. As Admin, I register NovaPay and paste their initial Month-1 policy statements. AlignGuard extracts each requirement into deterministic rules, checks them against our Company Baseline, and compiles a 3-layer policy stack."*

---

### Scene 3 — Month 1: Applicant Screening & Manager Staffing (`1:15 – 2:00`)
* **Screen 3A (Recruiter Gate):** Click **`Step 2: Screen Applicants`** (goes to `/screening`).
  1. Select **`NovaPay Real-Time Settlement Gateway`** and **Marcus Cole** $\rightarrow$ click **`Screen Applicant`** $\rightarrow$ shows **`BLOCKED`** (hard-blocker citations: missing NDA, background check).
  2. Toggle **`Compare Two`**, compare **Elena Vance** (`PROVISIONAL`, passes hard blockers, gets 14d grace tasks) vs **Marcus Cole** (`BLOCKED`).
* **Screen 3B (Manager Staffing):** Go to **Projects & Staffing (`/projects`)**.
  1. Select **`NovaPay Real-Time Settlement Gateway`**.
  2. Drag **Sophia Chen** from the **Unassigned Employee Bench** onto the Staffing Board $\rightarrow$ lands in **`Compliant & Active`** (`100%` project health!).
  3. Scroll down to show the **Interactive SVG Policy-to-Workforce Dependency Graph** connecting Company $\rightarrow$ NovaPay MSA $\rightarrow$ NovaPay SOW $\rightarrow$ Sophia Chen.
* **Narration:**  
  *"During Month 1 staffing, recruiters immediately see whether candidates can proceed directly, need conditional tasks, or are hard-blocked—with exact clause citations. Managers can also drag internal employees onto the project and verify compliance in one step."*

---

### Scene 4 — Month 8: Unsafe Clause Caught + Policy Change (`v1 -> v2`) (`2:00 – 2:55`)
* **Screen 4A (Appropriateness Safety Gate):** Open **Policy Studio (`/policies`)**.
  1. Select `Layer 3: Project SOW`, Target = **`NovaPay Real-Time Settlement Gateway`**, Title = **`NovaPay Settlement SOW Policy`**.
  2. Click **`⚠ Test Unsafe HR Clause`** preset (`adequate experience and agree to unpaid overtime`) $\rightarrow$ click **`Extract & Run Appropriateness Audit`**.
  3. Open **HITL Review Queue (`/reviews`)** $\rightarrow$ show **`BLOCK ACTIVATION`** (`legal_hr_risk` + `ambiguity`). Click **`Reject Draft`**.
* **Screen 4B (Valid Month-8 Change):** Go to **Overview (`/`)** $\rightarrow$ click **`Simulate Policy Change`**.
  1. Select **`NovaPay Real-Time Settlement Gateway`** and **`Valid Update: Add AWS SAA Cert (21d Grace)`** $\rightarrow$ click **`Run Live Simulation`**.
  2. Click **`Open Change Impact & Dispatched Notices →`** (`/impact`).
* **Visuals to highlight:** `NovaPay Settlement SOW Policy (v2)` diff chips, **Sophia Chen** moved to `REMEDIATION PENDING` with a 21-day deadline, and her tailored remediation email.
* **Narration:**  
  *"Fast-forward to Month 8: NovaPay modifies their SOW. First, our Appropriateness Agent catches an ambiguous, risky clause before it goes live. Next, when NovaPay adds a valid AWS certification rule with a 21-day grace period, AlignGuard diffs v1 to v2, re-evaluates Sophia automatically, and dispatches her exact remediation checklist and deadline."*

---

### Scene 5 — Remediation, RBAC & Audit Trail (`2:55 – 3:30`)
* **Screen 5A (Evidence Vault `/evidence`):** Select **Sophia Chen**, pick **`AWS SAA Certification`**, attach any PDF/image, click **`Submit for Verification`** $\rightarrow$ the card shows **`PENDING`** (an upload alone never makes anyone compliant). Click **`Verify`** as the reviewer $\rightarrow$ restores Sophia to **`COMPLIANT`** and closes her remediation task (check expiry countdown bar).
* **Screen 5B (RBAC & Audit `/audit`):** Switch **Role** dropdown from `Admin` $\rightarrow$ `Recruiter` (page refreshes and enforces `403 Forbidden`), then switch back to **`Compliance`** to reveal the **Immutable Audit Ledger** recording every action.
* **Closing Narration:**  
  *"Every policy change, AI audit, screening verdict, waiver, and certificate renewal is logged in an immutable audit trail—turning client compliance from spreadsheet chaos into an automated, explainable workflow."*
