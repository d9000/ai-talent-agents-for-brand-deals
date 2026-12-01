from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_app_settings, get_session
from app.config import Settings
from app.controllers import health_controller
from app.schemas.health import HealthResponse, ReadyResponse

router = APIRouter(tags=["system"])


@router.get("/healthz", response_model=HealthResponse)
async def healthz(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthResponse:
    return health_controller.health(settings)


@router.get("/readyz", response_model=ReadyResponse)
async def readyz(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReadyResponse:
    return await health_controller.ready(session)
