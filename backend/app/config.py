"""Application settings, loaded from environment variables (prefix PROFECTUS_).

Everything tunable lives here (model tiers, thresholds, window sizes), never in
code. In production the systemd unit loads them from /etc/profectus/profectus.env.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelTiers(BaseModel):
    """Claude model per tier. Requests reach Claude only via Hermes."""

    light: str = "claude-haiku-5-5"
    mid: str = "claude-sonnet-5-5"
    strong: str = "claude-opus-5-5"


class ModelPrice(BaseModel):
    """USD per million tokens, used to estimate cost in the LLM call log."""

    input_per_mtok: float
    output_per_mtok: float


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PROFECTUS_",
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )

    environment: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    log_json: bool = False

    database_url: str = "postgresql+psycopg://profectus:profectus@127.0.0.1:5432/profectus"

    # Web session (single-user login).
    session_secret: SecretStr = SecretStr("dev-only-change-me")
    session_max_age_s: int = 60 * 60 * 24 * 30
    session_https_only: bool = False

    # Learning engine.
    mastery_threshold: float = Field(default=0.85, ge=0, le=1)
    generation_window_size: int = Field(default=5, ge=1, description="Classes kept ready ahead")
    embedding_dim: int = 1024
    diagnostic_topics: int = Field(default=12, ge=1, le=40, description="Topics tested")
    diagnostic_min_coverage: float = Field(default=0.75, ge=0, le=1)
    # Milestone depth (CLAUDE.md principle 6): ~30 topics x ~2 classes.
    plan_target_topics: int = 30
    plan_min_topics: int = 20
    plan_max_topics: int = 40
    plan_classes_per_topic: int = 2
    class_minutes: int = Field(default=30, description="Typical class length")

    # LLM via Hermes (OpenAI-compatible API server).
    model_tiers: ModelTiers = ModelTiers()
    hermes_base_url: str = "http://127.0.0.1:8642/v1"
    hermes_api_key: SecretStr = SecretStr("")
    hermes_provider: str = "anthropic"
    # Keys of the named Hermes agents (one per role), written by deploy/lxc/hermes-agents.sh.
    hermes_agents_file: Path = Path("/etc/profectus/hermes-agents.json")
    # Curriculum discovery runs web research inside Hermes and can take minutes.
    hermes_timeout_s: float = 600.0
    llm_prices: dict[str, ModelPrice] = Field(default_factory=dict)

    # Morning email over SMTP. With no smtp_host, `send-morning-email` only prints it.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr = SecretStr("")
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    email_from: str | None = None
    # Public address of the web app, for links in emails (e.g. https://profectus.example.org).
    app_url: str | None = None

    # Built SPA served by the API in production (web/dist). Unset in dev.
    web_dist_dir: Path | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
