# AlignGuard — Project Policy & Continuous Compliance Platform

Hybrid deterministic rule engine + AI-assisted compliance governance for service-based companies managing multi-client, multi-project policies.

- **AI agents** read policy text, review it for legal/HR risk, conflicts, ambiguity and feasibility, and draft personalised notices.
- **A deterministic rule engine** makes every pass/fail decision (COMPLIANT / PROVISIONAL / BLOCKED), with exact clause citations.
- **Humans approve** every policy activation, every evidence verification, and every waiver.

## Architecture & Docs
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Detailed Build & Agent Prompts](docs/DETAILED_PROMPT.md)
- [File Structure](docs/FILE_STRUCTURE.md)
- [Demo Video Storyboard](docs/DEMO_VIDEO_SCRIPT.md)
- [System Architecture Diagram](docs/system-architecture.png)
- [End-to-End Workflow Diagram](docs/workflow-diagram.png)

## Quick Start

### Prerequisites
- Python 3.10+ and Node.js 20+
- (Optional) Docker, to run everything with Postgres via `docker compose up`

### 1. Backend API (FastAPI)
```bash
cd apps/api
python -m venv .venv

# macOS / Linux
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
uvicorn main:app --app-dir src --reload --port 8000
```
The API seeds a demo dataset on first start (SQLite file `alignguard.db`; delete it to reset).
Check it is up: <http://localhost:8000/health> · API docs: <http://localhost:8000/docs>

### 2. Frontend Web App (Next.js)
```bash
cd apps/web
npm install
npm run dev
```
Open <http://localhost:3000>.

### 3. Or run everything with Docker
```bash
docker compose up
```

## AI Agents: real LLM vs. offline fallback
By default the agents run in **offline mode** (`ALIGNGUARD_LLM_PROVIDER=heuristic`): deterministic pattern
extraction and rule-based review, so the demo works without any API key. To use a real LLM, copy
`apps/api/.env.example` to `apps/api/.env` and set:

```bash
ALIGNGUARD_LLM_PROVIDER=gemini        # or: openai
ALIGNGUARD_LLM_API_KEY=<your key>
ALIGNGUARD_LLM_MODEL=gemini-2.5-flash # or e.g. gpt-4o-mini
```
`GET /health` shows which mode is active (`agents.ai_enabled`).

Safety guarantees that hold in both modes:
- The extraction agent may only use the [canonical evidence vocabulary](apps/api/src/core/vocabulary.py); unknown
  evidence types or unsupported operators are flagged for the reviewer instead of silently failing everyone.
- The appropriateness review **always** runs the deterministic checks; LLM findings are added on top (tagged
  `source: "ai"`), hallucinated rule citations are dropped, and the LLM can never downgrade a block.
- AI-drafted notices must contain the exact deterministic deadline and every failed clause, or the template is used.
- LLM calls have a timeout, one retry on invalid JSON / 429 / 5xx, and run in parallel during change impact.

## Running Tests
```bash
cd apps/api
pytest -q
```
CI runs the backend tests plus the frontend type-check and build on every push and pull request
(`.github/workflows/ci.yml`).

## Implemented vs. Roadmap
| Area | Implemented (this repo) | Roadmap |
| :--- | :--- | :--- |
| Policy layers | 3-layer compile (Company → MSA → SOW), stricter-wins merge that enforces both requirements when they differ, versioning + diffs | Policy clause semantic search (pgvector) |
| Agents | Extraction, Appropriateness, Notification agents (Gemini/OpenAI or offline) with validation + guardrails | Agent eval dataset & accuracy dashboard |
| Compliance gate | Applicant screening + manager assignment, grace periods, waivers, grandfathering (`existing_staff_exempt`, `waiver_required`) | ATS / HRIS sync |
| Change impact | Re-evaluation, task creation/cancellation, notices only for new gaps, before/after compliance %, SLA risk | Teams / Slack bot delivery |
| Monitoring | In-process sweep: one reminder per 30/14/7/1-day window, expiry re-evaluation, overdue escalation | Durable workflow engine (Temporal / Celery) |
| Evidence | Upload (type/size checked) → **pending** → reviewer verifies/rejects | Encrypted object storage (S3/Blob), automated verification APIs |
| Platform | FastAPI + SQLite/Postgres, Next.js, Docker Compose, GitHub Actions CI | SSO/SAML, Terraform, observability |
