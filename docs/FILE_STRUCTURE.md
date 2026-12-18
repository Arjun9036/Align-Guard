# AlignGuard — Project File Structure

Actual monorepo layout (Next.js TypeScript frontend + FastAPI Python backend + deterministic rule engine + AI agents).
Items marked *roadmap* in the [README](../README.md#implemented-vs-roadmap) are not part of this tree yet.

```text
Align-Guard/
├── README.md                               # Setup, AI mode, tests, implemented vs. roadmap
├── .env.example
├── docker-compose.yml                      # Postgres (pgvector image) + API + web
├── .github/workflows/ci.yml                # Backend pytest + frontend type-check & build
├── docs/
│   ├── SYSTEM_ARCHITECTURE.md              # Architecture, ER model, hierarchy, & sequence flows
│   ├── DETAILED_PROMPT.md                  # Master build prompt & internal AI agent prompts
│   ├── FILE_STRUCTURE.md                   # This file
│   ├── DEMO_VIDEO_SCRIPT.md                # Scene-by-scene demo storyboard
│   ├── system-architecture.png
│   └── workflow-diagram.png
│
├── apps/
│   ├── web/                                # Next.js (App Router, TypeScript, Tailwind)
│   │   └── src/
│   │       ├── app/
│   │       │   ├── page.tsx                # Command center overview + live workflow simulator
│   │       │   ├── (recruiter)/screening/  # Applicant-to-project compliance gate
│   │       │   ├── (manager)/
│   │       │   │   ├── onboard/            # One-step client + project + policy onboarding
│   │       │   │   ├── projects/           # Project health & staffing board
│   │       │   │   ├── impact/             # Policy change impact & dispatched notices
│   │       │   │   └── waivers/            # Waiver requests & decisions
│   │       │   ├── (compliance)/
│   │       │   │   ├── policies/           # Policy studio: ingest text/PDF/DOCX, run agents
│   │       │   │   ├── reviews/            # HITL appropriateness review queue
│   │       │   │   └── audit/              # Audit log explorer
│   │       │   └── (self-service)/
│   │       │       ├── checklist/          # Personal remediation tasks & deadlines
│   │       │       └── evidence/           # Evidence upload (pending) + reviewer verify/reject
│   │       ├── components/                 # App shell, badges, drawer, cascade graph, simulator…
│   │       └── lib/api-client.ts           # Typed backend API client
│   │
│   └── api/                                # FastAPI backend (Python)
│       ├── pyproject.toml                  # Dependencies + pytest config
│       ├── alembic.ini, alembic/versions/  # Database migrations
│       └── src/
│           ├── main.py                     # App entry, router registration, background sweep loop, /health
│           ├── config.py                   # Settings (ALIGNGUARD_* env vars)
│           ├── seed.py                     # Demo dataset (3 clients, 3 projects, 7 people, policies)
│           ├── db/
│           │   ├── session.py
│           │   └── models/                 # organization, policy, compliance, governance (incl. AuditLog)
│           ├── schemas/
│           │   ├── api.py                  # Request models
│           │   └── agent_outputs.py        # Strict schemas for LLM structured outputs
│           ├── core/
│           │   ├── vocabulary.py           # Canonical evidence types, synonyms, operator validation
│           │   ├── policy_compiler.py      # 3-layer merge (strictest of every layer) & version diffing
│           │   ├── rule_engine.py          # Deterministic evaluation, waivers, grandfathering, citations
│           │   ├── document_parser.py      # PDF / DOCX / TXT text extraction
│           │   └── security.py             # JWT + role guards
│           ├── agents/
│           │   ├── llm_client.py           # Gemini / OpenAI structured calls: validation, retry, timeout
│           │   ├── extraction_agent.py     # Policy text -> PolicyRules (LLM or offline fallback)
│           │   ├── appropriateness_agent.py# Deterministic checks + LLM findings (additive only)
│           │   └── notification_agent.py   # Personalised notices with deadline/clause guardrail
│           ├── services/
│           │   ├── policy_service.py       # Ingest, versioning, HITL decision (state-guarded)
│           │   ├── assignment_service.py   # Screening / assignment gate, task sync & closure
│           │   ├── governance_service.py   # Evidence, evidence review, waivers, monitoring sweep
│           │   ├── notification_service.py # NotificationLog + optional Slack / Resend delivery
│           │   └── audit_service.py        # Audit writer
│           ├── workflows/
│           │   └── policy_change_job.py    # Re-evaluation, new-gap notices, PM impact summary
│           └── api/v1/
│               ├── routes_auth.py
│               ├── routes_policies.py
│               ├── routes_assignments.py   # Clients, projects, persons, assignments, dashboard
│               └── routes_governance.py    # Evidence, waivers, sweep, tasks, notifications, audit
│
└── tests/
    ├── conftest.py                         # Seeded in-memory DB fixture, LLM disabled
    ├── unit/                               # Compiler, rule engine, extraction, agent safety
    └── integration/                        # End-to-end workflows + core regression tests
```
