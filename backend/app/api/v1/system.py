from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_app_settings
from app.config import Settings
from app.controllers import system_controller
from app.schemas.system import SystemInfoResponse

router = APIRouter(tags=["system"])


@router.get("/system/info", response_model=SystemInfoResponse)
async def system_info(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SystemInfoResponse:
    return system_controller.get_info(settings)
