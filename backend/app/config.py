from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    app_origin: str = "http://localhost:8000"
    app_version: str = "0.1.0"
    port: int = 8000
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5433/talent_agent"

    demo_username: str = "demo"
    demo_password: str = "change-me"

    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    llm_primary_provider: str = "openai"
    llm_primary_model: str = "gpt-6.2-sol"
    llm_primary_effort: str = "high"
    llm_fallback_provider: str = "google"
    llm_fallback_model: str = "gemini-4-hydrogen"
    llm_fallback_effort: str = "xhigh"
    llm_fallback_enabled: bool = True
    llm_temperature: float | None = None
    llm_max_output_tokens: int = 8192
    llm_primary_timeout_seconds: int = 120
    llm_fallback_timeout_seconds: int = 120
    llm_primary_ttft_timeout_seconds: int = 30
    llm_fallback_ttft_timeout_seconds: int = 60
    llm_primary_retries: int = 1
    llm_primary_input_price: Decimal = Decimal("2.00")
    llm_primary_cached_input_price: Decimal = Decimal("0.10")
    llm_primary_output_price: Decimal = Decimal("10.00")
    llm_fallback_input_price: Decimal = Decimal("1.50")
    llm_fallback_cached_input_price: Decimal = Decimal("0.075")
    llm_fallback_output_price: Decimal = Decimal("7.50")
    llm_circuit_failures: int = 3
    llm_circuit_cooldown_seconds: int = 60

    sentry_dsn: str = ""
    sentry_environment: str = "development"
    sentry_traces_sample_rate: float = 0.1

    session_idle_minutes: int = 480
    session_absolute_hours: int = 24
    session_touch_seconds: int = 60
    max_message_chars: int = 4000

    log_level: str = "INFO"
    seed_on_startup: bool = True
    run_migrations_on_startup: bool = True

    frontend_dist_dir: Path | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        if value.startswith("postgres://"):
            return "postgresql+asyncpg://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            return "postgresql+asyncpg://" + value.removeprefix("postgresql://")
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def resolved_frontend_dist_dir(self) -> Path:
        if self.frontend_dist_dir is not None:
            return self.frontend_dist_dir
        return Path(__file__).resolve().parents[2] / "frontend" / "dist"


@lru_cache
def get_settings() -> Settings:
    return Settings()
