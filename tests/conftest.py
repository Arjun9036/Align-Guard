"""Shared pytest fixtures: an isolated in-memory database seeded with the demo dataset."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import db.models  # noqa: F401
from config import settings
from db.session import Base, get_db
from main import app
from seed import seed_initial_data


@pytest.fixture(autouse=True)
def _isolate_settings(tmp_path, monkeypatch):
    """Never call a real LLM or write evidence files into the repo during tests."""
    monkeypatch.setattr(settings, "llm_provider", "heuristic")
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path / "evidence"))
    monkeypatch.setattr(settings, "slack_webhook_url", None)
    monkeypatch.setattr(settings, "resend_api_key", None)


@pytest.fixture
def seeded():
    """Return (TestClient, SessionFactory) backed by a fresh seeded in-memory database."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with session_factory() as db:
        seed_initial_data(db)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
