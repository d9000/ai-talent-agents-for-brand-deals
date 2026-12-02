import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.controllers import health_controller
from app.lib.logging import configure_logging
from app.lib.sentry import init_sentry
from app.types.errors import AppError


def test_logging_and_sentry_noop_paths() -> None:
    development = Settings(_env_file=None, app_env="development", log_level="DEBUG")
    production = Settings(_env_file=None, app_env="production", log_level="WARNING")

    configure_logging(development)
    configure_logging(production)
    init_sentry(Settings(_env_file=None, app_env="test", sentry_dsn=""))


@pytest.mark.asyncio
async def test_ready_maps_database_failure_to_503(monkeypatch) -> None:
    async def fail(_session) -> None:
        raise SQLAlchemyError("down")

    monkeypatch.setattr("app.controllers.health_controller.health_queries.ping", fail)

    with pytest.raises(AppError) as caught:
        await health_controller.ready(object())  # type: ignore[arg-type]

    assert caught.value.status_code == 503
    assert caught.value.code == "DATABASE_UNAVAILABLE"
