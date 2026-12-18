# AlignGuard — Project Policy & Continuous Compliance Platform

Hybrid deterministic rule engine + AI-assisted compliance governance for service-based companies managing multi-client, multi-project policies.

## Architecture & Docs
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Detailed Build & Agent Prompts](docs/DETAILED_PROMPT.md)
- [File Structure](docs/FILE_STRUCTURE.md)
- [Demo Video Storyboard](docs/DEMO_VIDEO_SCRIPT.md)
- [System Architecture Diagram](docs/system-architecture.png)
- [End-to-End Workflow Diagram](docs/workflow-diagram.png)

## Quick Start

### 1. Backend API (FastAPI)
```bash
cd apps/api
.venv/bin/uvicorn main:app --reload --port 8000
```
Run backend tests:
```bash
cd apps/api
.venv/bin/pytest -v
```

### 2. Frontend Web App (Next.js)
```bash
cd apps/web
npm run dev
```
Open `http://localhost:3000`.
