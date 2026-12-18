# AlignGuard — Project File Structure

This document defines the recommended monorepo layout for **AlignGuard** (Next.js TypeScript frontend + FastAPI Python backend + Deterministic Rule Engine + AI Agents + Durable Workflows + PostgreSQL).

```text
Align Guard/
├── README.md
├── .env.example
├── docker-compose.yml                      # Local Postgres (pgvector), Redis/Temporal, MinIO (S3)
├── docs/
│   ├── SYSTEM_ARCHITECTURE.md              # Architecture, ER model, hierarchy, & sequence flows
│   ├── DETAILED_PROMPT.md                  # Master build prompt & internal AI agent prompts
│   ├── FILE_STRUCTURE.md                   # Annotated repository layout
│   ├── system-architecture.png             # System architecture diagram
│   └── workflow-diagram.png                # End-to-end workflow diagram
│
├── apps/
│   ├── web/                                # Next.js (App Router, TypeScript, Tailwind, shadcn/ui)
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   └── src/
│   │       ├── app/
│   │       │   ├── layout.tsx
│   │       │   ├── page.tsx
│   │       │   ├── (recruiter)/            # Recruiter / Staffing Portal
│   │       │   │   └── screening/page.tsx  # Applicant-to-project compliance gate UI
│   │       │   ├── (manager)/              # PM / Account Manager Dashboard
│   │       │   │   ├── projects/page.tsx   # Project health, assign employee to project, SLA risks
│   │       │   │   ├── impact/page.tsx     # Policy change impact & affected staff view
│   │       │   │   └── waivers/page.tsx    # Waiver requests & deadline escalations
│   │       │   ├── (compliance)/           # Compliance & Legal Admin Console
│   │       │   │   ├── policies/page.tsx   # 3-layer policy editor (Baseline / MSA / SOW)
│   │       │   │   ├── reviews/page.tsx    # Appropriateness Agent report review (HITL queue)
│   │       │   │   └── audit/page.tsx      # Immutable audit log explorer
│   │       │   └── (self-service)/         # Employee / Applicant Self-Service Portal
│   │       │       ├── checklist/page.tsx  # Personal remediation tasks & deadlines
│   │       │       └── evidence/page.tsx   # Upload & track certificates, NDAs, training
│   │       ├── components/
│   │       │   ├── ui/                     # Shared design-system primitives
│   │       │   ├── compliance-badge.tsx    # COMPLIANT / PROVISIONAL / BLOCKED status badge
│   │       │   ├── policy-diff-viewer.tsx  # v1 -> v2 rule diff comparison UI
│   │       │   └── citation-drawer.tsx     # Exact clause_ref & gap explanation drawer
│   │       ├── lib/
│   │       │   ├── api-client.ts           # Typed backend API client
│   │       │   └── auth.ts                 # RBAC session helpers
│   │       └── types/
│   │           └── domain.ts               # Shared TypeScript domain models
│   │
│   └── api/                                # FastAPI Backend (Python)
│       ├── pyproject.toml
│       ├── alembic.ini
│       ├── alembic/
│       │   └── versions/                   # PostgreSQL + pgvector migrations
│       └── src/
│           ├── main.py                     # FastAPI entrypoint, middleware, router registration
│           ├── config.py                   # Settings & environment validation
│           ├── db/
│           │   ├── session.py              # Async SQLAlchemy / PostgreSQL pool
│           │   └── models/                 # ORM models matching core entities
│           │       ├── organization.py     # Client, Project, Person
│           │       ├── policy.py           # PolicyDocument, PolicyVersion, PolicyRule
│           │       ├── compliance.py       # ProjectAssignment, ComplianceEvaluation, EvidenceRecord
│           │       ├── governance.py       # RemediationTask, WaiverRequest
│           │       └── audit.py            # Immutable AuditLog model
│           ├── schemas/                    # Pydantic request/response & JSON Schema contracts
│           │   ├── policy.py
│           │   ├── evaluation.py
│           │   ├── agent_outputs.py        # Strict schemas for LLM structured outputs
│           │   └── workflow.py
│           ├── core/
│           │   ├── security.py             # AuthN / RBAC guards (Recruiter, PM, Legal, Employee)
│           │   ├── policy_compiler.py      # 3-layer inheritance (Baseline -> MSA -> SOW) & diffing
│           │   └── rule_engine.py          # Deterministic evaluation, grandfathering, & citation builder
│           ├── agents/                     # AI Agent Layer (bounded, structured JSON only)
│           │   ├── llm_client.py           # Model wrapper with JSON schema validation & retries
│           │   ├── extraction_agent.py     # Unstructured policy text -> PolicyRules
│           │   ├── appropriateness_agent.py# Conflicts, ambiguity, legal/HR & feasibility checks
│           │   └── notification_agent.py   # Personalized remediation notices & PM summaries
│           ├── services/
│           │   ├── policy_service.py       # Versioning, HITL activation, diff orchestration
│           │   ├── assignment_service.py   # Applicant screening & Manager-to-Employee assignment
│           │   ├── evidence_service.py     # Encrypted object storage & expiry management
│           │   ├── waiver_service.py       # Exception requests & approval lifecycle
│           │   ├── audit_service.py        # Append-only audit writer
│           │   └── notification_service.py # Email / Slack / MS Teams dispatchers
│           ├── workflows/                  # Durable background jobs (Temporal / Celery / ARQ)
│           │   ├── policy_change_job.py    # Re-evaluate active staff on v1 -> v2 activation
│           │   ├── expiry_monitor_job.py   # Daily/hourly check for 30/14/7d expirations
│           │   └── escalation_job.py       # Grace reminders (50%/80%) & overdue SLA escalations
│           └── api/
│               └── v1/
│                   ├── routes_policies.py  # Upload, extract, appropriateness check, approve/activate
│                   ├── routes_projects.py  # Client/project CRUD & employee assignment endpoint
│                   ├── routes_screening.py # Applicant & employee deterministic compliance gate
│                   ├── routes_evidence.py  # Upload/verify/list evidence records
│                   ├── routes_waivers.py   # Request & approve/reject waivers
│                   └── routes_audit.py     # Query audit logs & project compliance health
│
├── tests/
│   ├── unit/
│   │   ├── test_policy_compiler.py         # Layer precedence & stricter-wins tests
│   │   ├── test_rule_engine.py             # Pass, provisional, blocked, grandfathering, expiry tests
│   │   └── test_agent_schemas.py           # Strict JSON schema parsing tests
│   ├── integration/
│   │   ├── test_applicant_gate.py          # Applicant screening API flow
│   │   ├── test_manager_assignment.py      # Manager assigning project to employee flow
│   │   └── test_policy_change_impact.py    # v1 -> v2 diff, re-eval, & remediation creation
│   └── fixtures/
│       └── seed_scenario.py                # Demo dataset (Company, MSA, SOW v1->v2, Staff, Applicant)
│
└── infra/
    ├── terraform/                          # Cloud DB, encrypted S3/GCS vault, worker queues
    └── github/workflows/                   # CI lint, typecheck, & pytest suite
```
