import structlog
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.queries import health_queries
from app.schemas.health import HealthResponse, ReadyResponse
from app.types.errors import AppError

logger = structlog.get_logger(__name__)


def health(settings: Settings) -> HealthResponse:
    return HealthResponse(status="ok", version=settings.app_version)


async def ready(session: AsyncSession) -> ReadyResponse:
    try:
        await health_queries.ping(session)
    except SQLAlchemyError as exc:
        logger.warning("database_readiness_failed", error_class=type(exc).__name__)
        raise AppError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            title="Database unavailable",
            detail="The database is not reachable.",
        ) from exc
    return ReadyResponse(status="ready", database="ok")
