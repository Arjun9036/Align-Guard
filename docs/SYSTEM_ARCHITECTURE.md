# AlignGuard — System Architecture

> **Scope note:** this document describes the target architecture. Components such as Temporal, pgvector search,
> object storage, GraphQL, Teams delivery and HRIS sync are on the roadmap; see
> [README → Implemented vs. Roadmap](../README.md#implemented-vs-roadmap) for what the code does today.

## 1. Architectural Philosophy: Hybrid Deterministic + Agentic Design

Compliance decisions directly affect hiring eligibility, client SLAs, and legal exposure. Therefore, AlignGuard separates **probabilistic AI reasoning** from **deterministic enforcement**:

* **AI Agents handle unstructured work:** parsing policy PDFs/emails into structured rules, detecting ambiguity or cross-policy conflicts, analyzing change impact, and drafting personalized remediation messages.
* **Deterministic Rule Engine handles decisions:** evaluating an applicant or employee against active rules, checking evidence expiration dates, computing grace-period deadlines, and triggering escalations.
* **Human-in-the-Loop (HITL) governs policy activation & exceptions:** no AI-flagged policy conflict or candidate rejection is final without transparent citations and an auditable approval/override path.

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Clients["Client Interfaces (RBAC)"]
        UI_Recruiter["Recruiter / Staffing Portal"]
        UI_PM["PM / Account Manager Dashboard"]
        UI_Compliance["Compliance & Legal Review Console"]
        UI_Employee["Employee / Applicant Self-Service"]
    end

    subgraph Gateway["API & Orchestration Layer"]
        API["REST / GraphQL API Gateway + AuthN/RBAC"]
        Workflow["Durable Workflow Engine (Timers, Retries, Escalations)"]
    end

    subgraph Core["Core Services"]
        PolicySvc["Policy & Hierarchy Service (Versioning + Diffs)"]
        RuleEngine["Deterministic Compliance Rule Engine"]
        EvidenceSvc["Evidence & Expiration Vault"]
        WaiverSvc["Exception & Waiver Service"]
        AuditSvc["Immutable Audit Log"]
    end

    subgraph Agents["AI Agent Layer"]
        Agent_Parser["Policy Extraction Agent"]
        Agent_Approp["Policy Appropriateness Agent"]
        Agent_Impact["Change Impact & Notification Agent"]
    end

    subgraph Integrations["External Integrations"]
        Ext_HRIS["ATS / HRIS Sync"]
        Ext_Notify["Email / Slack / MS Teams"]
        Ext_Docs["Object Storage (PDFs, Certs, NDAs)"]
    end

    subgraph Data["Persistence Layer"]
        DB_PG[("PostgreSQL (Relational + JSONB Rules)")]
        DB_Vec[("Vector Store (Policy Clause Search)")]
    end

    UI_Recruiter --> API
    UI_PM --> API
    UI_Compliance --> API
    UI_Employee --> API

    API --> PolicySvc
    API --> RuleEngine
    API --> EvidenceSvc
    API --> WaiverSvc
    API --> Workflow

    PolicySvc --> Agent_Parser
    PolicySvc --> Agent_Approp
    Workflow --> Agent_Impact
    Workflow --> RuleEngine
    Workflow --> Ext_Notify

    RuleEngine --> PolicySvc
    RuleEngine --> EvidenceSvc
    RuleEngine --> WaiverSvc

    PolicySvc --> AuditSvc
    RuleEngine --> AuditSvc
    WaiverSvc --> AuditSvc

    PolicySvc --> DB_PG
    PolicySvc --> DB_Vec
    EvidenceSvc --> DB_PG
    EvidenceSvc --> Ext_Docs
    Ext_HRIS --> API
```

---

## 3. Three-Layer Policy Hierarchy & Inheritance

Policies are never evaluated in isolation. Every project's effective policy set is compiled by merging three hierarchical layers:

```mermaid
flowchart LR
    L1["Layer 1: Company Baseline Policies"] --> Merge["Policy Compiler"]
    L2["Layer 2: Client Master Policies (MSA)"] --> Merge
    L3["Layer 3: Project-Specific Policies (SOW)"] --> Merge
    Merge --> Effective["Effective Project Policy Stack (Versioned)"]
```

### Precedence & Conflict Rules
1. **Additive by default:** A project inherits all active rules from Company Baseline and Client MSA, plus its own SOW rules.
2. **Stricter-wins rule:** If Company Baseline requires `background_check = standard` and Project requires `background_check = enhanced`, `enhanced` applies.
3. **Baseline protection:** If a Client or Project rule attempts to *weaken* or *violate* a mandatory Company Baseline (e.g., labor law, data privacy, non-discrimination), the **Policy Appropriateness Agent** blocks auto-activation and routes it to Compliance/Legal review.

---

## 4. Core Domain Data Model

```mermaid
erDiagram
    CLIENT ||--o{ PROJECT : owns
    CLIENT ||--o{ POLICY_DOCUMENT : has_msa_policies
    PROJECT ||--o{ POLICY_DOCUMENT : has_sow_policies
    POLICY_DOCUMENT ||--o{ POLICY_VERSION : tracks
    POLICY_VERSION ||--o{ POLICY_RULE : defines
    PROJECT ||--o{ PROJECT_ASSIGNMENT : staffs
    PERSON ||--o{ PROJECT_ASSIGNMENT : holds
    PERSON ||--o{ EVIDENCE_RECORD : submits
    PROJECT_ASSIGNMENT ||--o{ COMPLIANCE_EVALUATION : evaluated_by
    PROJECT_ASSIGNMENT ||--o{ WAIVER_REQUEST : may_have
    POLICY_RULE ||--o{ WAIVER_REQUEST : exempts
    PROJECT_ASSIGNMENT ||--o{ REMEDIATION_TASK : generates
```

### Key Entity Specifications

| Entity | Purpose | Critical Fields |
| :--- | :--- | :--- |
| **`PolicyVersion`** | Immutable snapshot of a policy document | `id`, `scope_type (company\|client\|project)`, `scope_id`, `version_number`, `status (draft\|in_review\|active\|superseded)`, `effective_at`, `diff_summary`, `appropriateness_report_id` |
| **`PolicyRule`** | Machine-evaluatable rule extracted from a policy | `id`, `policy_version_id`, `clause_ref`, `title`, `category (identity\|security\|cert\|location\|legal\|tooling)`, `severity (hard_blocker\|provisional\|advisory)`, `condition_json`, `grace_period_days`, `grandfathering_mode (none\|existing_staff\|with_waiver)`, `evidence_type`, `validity_days` |
| **`Person`** | Applicant or active employee | `id`, `type (applicant\|employee)`, `attributes_json (location, role, clearance, skills)`, `hris_external_id` |
| **`EvidenceRecord`** | Verifiable proof of compliance | `id`, `person_id`, `evidence_type`, `document_uri`, `verification_status (pending\|verified\|rejected\|expired)`, `verified_by`, `issued_at`, `expires_at` |
| **`ProjectAssignment`** | Mapping of a person to a project | `id`, `person_id`, `project_id`, `status (applied\|provisional\|compliant\|remediation_pending\|non_compliant\|suspended)`, `assigned_at` |
| **`ComplianceEvaluation`** | Point-in-time deterministic check result | `id`, `assignment_id`, `policy_version_stack`, `overall_status`, `rule_results_json (rule_id, pass/fail, citation, gap)`, `evaluated_at` |
| **`RemediationTask`** | Action item with deadline when non-compliant | `id`, `assignment_id`, `rule_id`, `status (open\|submitted\|completed\|overdue\|waived)`, `due_at`, `escalation_level`, `last_notified_at` |
| **`WaiverRequest`** | Formal exception or deadline extension | `id`, `assignment_id`, `rule_id`, `waiver_type (temporary_extension\|permanent_exemption)`, `justification`, `requested_by`, `approved_by`, `expires_at`, `status` |
| **`AuditLog`** | Append-only compliance ledger | `id`, `actor_id`, `actor_type (user\|agent\|system)`, `action`, `entity_type`, `entity_id`, `payload_json`, `created_at` |

---

## 5. Core Workflows & Agent Responsibilities

### Workflow A: Policy Ingestion & Appropriateness Check

```mermaid
sequenceDiagram
    actor AM as Account Manager / Client Ops
    participant PS as Policy Service
    participant Parser as Policy Extraction Agent
    participant Approp as Policy Appropriateness Agent
    actor Legal as Compliance Reviewer

    AM->>PS: Upload new or updated policy document
    PS->>Parser: Parse text into structured PolicyRules + citations
    Parser-->>PS: Draft PolicyVersion + PolicyRules
    PS->>Approp: Validate rules against Company Baseline, MSA, and HR/Legal criteria
    Approp-->>PS: Appropriateness Report (Conflicts, Ambiguities, Feasibility Risks)
    PS->>Legal: Route draft + report for review
    Legal-->>PS: Approve / Request Edit / Reject
    PS->>PS: Activate PolicyVersion (triggers Change Impact Workflow if update)
```

**What the Policy Appropriateness Agent checks:**
1. **Cross-Layer Conflicts:** Does a new project rule contradict Company Baseline (e.g., labor laws, working hours, prohibited background checks) or Client MSA?
2. **Internal Contradictions:** Does Rule A conflict with existing Rule B on the same project?
3. **Ambiguity & Testability:** Are terms vague (e.g., *"adequate cloud experience"*) rather than verifiable (e.g., *"AWS Solutions Architect Associate or 2+ years verified AWS production experience"*)?
4. **Timeline & Operational Feasibility:** Is the proposed compliance deadline realistic (e.g., requiring a 6-week security clearance within 48 hours)?
5. **Severity Classification Check:** Flags if a minor administrative requirement was mislabeled as a `hard_blocker` or a legal requirement as `advisory`.

---

### Workflow B: Onboarding & Employee Assignment Compliance Gate

1. **Two Entry Paths:**
   * **Applicant Screening Path:** Recruiter maps an **Applicant** to a **Project** (or applicant submits an application).
   * **Manager Assignment Path:** A **Manager (PM / Resource Manager)** assigns an existing **Employee** directly to a **Project**.
2. In both paths, the **Deterministic Rule Engine** compiles the project's active `Effective Policy Stack` and evaluates the person's `Person.attributes_json`, `EvidenceRecord`s, and active `WaiverRequest`s against every `PolicyRule`.
3. Outcomes:
   * **COMPLIANT (Proceed / Activate Assignment):** All `hard_blocker` and `provisional` rules pass. Applicant moves directly to next stage, or the employee's project assignment becomes immediately `active`.
   * **CONDITIONAL (Provisional Proceed / Assign):** All `hard_blocker` rules pass, but one or more `provisional` rules have gaps. The person can proceed/be assigned conditionally, and `RemediationTask`s are auto-created with `due_at = start_date + grace_period_days`.
   * **BLOCKED (Action Required / Reject):** One or more `hard_blocker` rules fail. The UI outputs exact failed clauses, missing evidence, and remediation steps (or allows requesting a client waiver if eligible).

---

### Workflow C: Policy Change Impact, Re-Evaluation & Notification

```mermaid
sequenceDiagram
    participant PS as Policy Service
    participant WF as Workflow Engine
    participant RE as Rule Engine
    participant Impact as Change Impact & Notification Agent
    participant Notify as Slack / Teams / Email
    actor Staff as Project Staff & PM

    PS->>WF: Event: PolicyVersionActivated (v1 -> v2)
    WF->>PS: Compute Rule Diff (Added, Modified, Tightened, Removed)
    WF->>RE: Re-evaluate all active ProjectAssignments on affected project(s)
    RE-->>WF: List of newly non-compliant staff + specific rule gaps
    WF->>WF: Apply grandfathering rules & create RemediationTasks with due_at
    WF->>Impact: Generate tailored compliance notices per person + summary for PM
    Impact-->>Notify: Send personalized action checklist + deadline + upload link
    Notify-->>Staff: Delivered via preferred channel
```

**Grace Period & Grandfathering Logic:**
* If `grandfathering_mode == existing_staff`: Active personnel assigned before `v2.effective_at` remain compliant (tagged `grandfathered`); only new applicants must meet `v2`.
* If `grandfathering_mode == none`: Active personnel become `remediation_pending`, receive a `RemediationTask` with `due_at = now + rule.grace_period_days`, and remain eligible to work during the grace window.

---

### Workflow D: Continuous Expiration Monitoring & Escalations

A scheduled daily/hourly job in the **Workflow Engine** monitors:
1. **Expiring Evidence:** Alerts at `30 days`, `14 days`, `7 days`, and `1 day` before `EvidenceRecord.expires_at`.
2. **Grace Period Reminders:** Nudges assignee at 50% and 80% of grace window elapsed.
3. **Deadline Breach Escalations:**
   * **T+0 (Overdue):** Task marked `overdue`; assignment status flips to `non_compliant`; Project Manager & Account Manager notified of client SLA risk.
   * **T+N days (Critical Breach):** For `hard_blocker` rules, triggers access-hold recommendation / project suspension workflow unless an approved `WaiverRequest` is logged.

---

## 6. Non-Functional Requirements & Guardrails

* **Explainability:** Every rule evaluation stores the exact `clause_ref`, rule version, input attribute values, and pass/fail reason. Zero silent AI decisions.
* **PII & Data Minimization:** Sensitive documents (passports, background checks) stored encrypted at rest with signed short-lived URLs; LLMs receive anonymized or structured attribute metadata rather than raw PII documents whenever possible.
* **Idempotent Workflows:** Policy decisions are state-guarded (only `in_review` drafts can be decided, so retries return 409 instead of re-running impact), change-impact notices go only to people with *new* gaps, and expiry reminders are de-duplicated per 30/14/7/1-day window.
* **Auditability:** Every state change (`PolicyVersion`, `ComplianceEvaluation`, `WaiverRequest`, `NotificationTask`) writes to `AuditLog`.

---

## 7. Recommended Tech Stack (target)

* **Frontend:** Next.js (TypeScript) + Tailwind CSS + shadcn/ui (role-based dashboards for Recruiters, PMs, Compliance Reviewers, and Employee Self-Service).
* **Backend API:** Python (FastAPI) or TypeScript (NestJS) — FastAPI pairs cleanly with LLM/agent SDKs and Pydantic rule validation.
* **Database & Search:** PostgreSQL (JSONB for `condition_json` and `rule_results_json`) + `pgvector` for semantic policy search.
* **Workflow & Scheduling:** Temporal (ideal for long-running multi-week grace period timers, reminders, and escalations) or BullMQ / Celery Beat.
* **AI Orchestration:** Structured-output LLM calls (JSON Schema / Pydantic enforced) for Policy Extraction, Appropriateness Review, and Notification Drafting.
* **Notifications & Integrations:** Resend/SendGrid (Email), Slack/MS Teams Bot API, S3/GCS (Encrypted Evidence Vault), Webhooks for ATS/HRIS sync.

---

## 8. Phased Delivery Roadmap

| Phase | Scope | Key Deliverables |
| :--- | :--- | :--- |
| **Phase 1: MVP** | Single-project & multi-project core loop | Policy ingestion + structured rule editor, Appropriateness Agent, Applicant Gate, Policy Update diff + re-evaluation + Email notifications, Basic Audit Log. |
| **Phase 2: Operational Governance** | Scale & real-world edge cases | 3-tier hierarchy (Company/MSA/SOW), Evidence Vault + expiration reminders, Waiver/Exception workflow, PM SLA Risk Dashboard, Slack/Teams alerts. |
| **Phase 3: Enterprise** | Deep automation | ATS/HRIS two-way sync, SSO/SAML, Temporal-backed multi-stage escalations, Automated evidence verification integrations (background check & LMS APIs). |
