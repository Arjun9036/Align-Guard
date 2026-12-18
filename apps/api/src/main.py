"""FastAPI entrypoint for AlignGuard with background expiry/escalation scheduler."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from agents.llm_client import llm_mode
from api.v1.routes_assignments import router as assignments_router
from api.v1.routes_auth import router as auth_router
from api.v1.routes_governance import router as governance_router
from api.v1.routes_policies import router as policies_router
from config import settings
from db.session import Base, SessionLocal, engine
import db.models  # noqa: F401
from seed import seed_initial_data
from services.governance_service import run_monitoring_sweep

logger = logging.getLogger(__name__)


async def _background_monitoring_loop() -> None:
    """Periodically check expiring evidence and overdue remediation tasks."""
    interval = max(30, settings.sweep_interval_seconds)
    while True:
        await asyncio.sleep(interval)
        db = SessionLocal()
        try:
            run_monitoring_sweep(db)
        except Exception as exc:
            logger.warning("Background monitoring sweep failed: %s", exc)
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    if "projects" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("projects")}
        if "duration_months" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE projects ADD COLUMN duration_months INTEGER DEFAULT 18"))
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()

    monitor_task: asyncio.Task | None = None
    if settings.sweep_interval_seconds > 0:
        monitor_task = asyncio.create_task(_background_monitoring_loop())

    try:
        yield
    finally:
        if monitor_task is not None:
            monitor_task.cancel()
            try:
                await monitor_task
            except asyncio.CancelledError:
                pass


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(policies_router, prefix=settings.api_v1_prefix)
app.include_router(assignments_router, prefix=settings.api_v1_prefix)
app.include_router(governance_router, prefix=settings.api_v1_prefix)


@app.get("/health")
def health() -> dict:
    # Shows whether the agents run on a real LLM or the deterministic fallback (no hidden mode).
    return {"status": "ok", "service": settings.app_name, "agents": llm_mode()}
