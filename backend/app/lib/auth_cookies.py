from starlette.responses import Response

from app.config import Settings

SESSION_COOKIE = "session"
PRODUCTION_SESSION_COOKIE = "__Host-session"


def session_cookie_name(settings: Settings) -> str:
    return PRODUCTION_SESSION_COOKIE if settings.is_production else SESSION_COOKIE


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=session_cookie_name(settings),
        value=token,
        max_age=settings.session_absolute_hours * 3600,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=session_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )
