from pathlib import Path

from app.config import Settings
from app.types.errors import AppError


def test_settings_production_flag_and_frontend_path() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        app_version="9.9.9",
        openai_api_key=None,
        gemini_api_key=None,
    )

    assert settings.is_production is True
    assert settings.app_version == "9.9.9"
    assert settings.resolved_frontend_dist_dir.name == "dist"
    assert settings.resolved_frontend_dist_dir.parent.name == "frontend"


def test_settings_development_is_not_production() -> None:
    settings = Settings(_env_file=None, app_env="development")

    assert settings.is_production is False
    assert settings.resolved_frontend_dist_dir == (
        Path(__file__).resolve().parents[3] / "frontend" / "dist"
    )


def test_app_error_carries_problem_fields() -> None:
    error = AppError(
        status_code=403,
        code="FORBIDDEN",
        title="Not allowed",
        detail="This action is outside the acting scope.",
    )

    assert isinstance(error, Exception)
    assert error.status_code == 403
    assert error.code == "FORBIDDEN"
    assert error.title == "Not allowed"
    assert str(error) == "This action is outside the acting scope."


def test_database_url_normalizes_railway_postgres_urls() -> None:
    postgres = Settings(
        _env_file=None,
        database_url="postgres://user:pass@postgres.railway.internal:5432/railway",
    )
    postgresql = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@postgres.railway.internal:5432/railway",
    )
    asyncpg = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@postgres.railway.internal:5432/railway",
    )

    assert postgres.database_url.startswith("postgresql+asyncpg://")
    assert postgresql.database_url.startswith("postgresql+asyncpg://")
    assert asyncpg.database_url.startswith("postgresql+asyncpg://")
