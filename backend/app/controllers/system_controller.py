from app.config import Settings
from app.schemas.system import SystemInfoResponse


def get_info(settings: Settings) -> SystemInfoResponse:
    return SystemInfoResponse(
        name="AI Talent Agent",
        version=settings.app_version,
        environment=settings.app_env,
    )
