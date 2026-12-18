"""Application configuration for AlignGuard API."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "AlignGuard API"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./alignguard.db"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # AI Agent settings ("heuristic" | "openai" | "gemini")
    llm_provider: str = "heuristic"
    llm_api_key: str | None = None
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 20.0
    llm_max_attempts: int = 2  # retries only on invalid JSON / 429 / 5xx, never on timeouts
    llm_notification_workers: int = 8  # parallel notification drafting during policy-change impact

    # Security & RBAC
    jwt_secret: str = "alignguard-dev-secret-change-in-prod"
    auth_required: bool = False  # Set true in production to require Bearer JWT on protected endpoints

    # Storage & Background Monitoring
    evidence_storage_dir: str = "./storage/evidence"
    sweep_interval_seconds: int = 3600  # 0 disables background loop

    # Real notification channels (optional; always recorded in NotificationLog)
    slack_webhook_url: str | None = None
    resend_api_key: str | None = None
    email_from: str = "compliance@alignguard.local"

    model_config = {"env_prefix": "ALIGNGUARD_", "env_file": (".env", "../../.env"), "extra": "ignore"}


settings = Settings()
