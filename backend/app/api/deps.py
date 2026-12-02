from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from secrets import compare_digest
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import auth_commands
from app.config import Settings
from app.db.session import session_factory
from app.entities.auth import ActingRole, Principal
from app.lib.auth_cookies import session_cookie_name
from app.lib.auth_tokens import hash_session_token
from app.lib.rate_limit import LOGIN_ATTEMPTS, LOGIN_WINDOW_SECONDS, rate_limiter
from app.queries import auth_queries
from app.types.errors import AppError


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


async def get_principal(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Principal:
    token = request.cookies.get(session_cookie_name(settings))
    if not token:
        raise _unauthenticated()

    row = await auth_queries.get_session_by_token_hash(session, hash_session_token(token))
    now = datetime.now(tz=UTC)
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise _unauthenticated()
    if row.last_seen_at + timedelta(minutes=settings.session_idle_minutes) < now:
        raise _unauthenticated()
    if now - row.last_seen_at >= timedelta(seconds=settings.session_touch_seconds):
        await auth_commands.touch_session(session, row, now)
        await session.commit()

    return Principal(
        session_id=row.id,
        username=row.username,
        acting_role=cast(ActingRole, row.acting_role),
        acting_creator_id=row.acting_creator_id,
        csrf_token=row.csrf_token,
    )


async def require_same_origin(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    origin = request.headers.get("Origin")
    if origin is not None and origin.rstrip("/") != settings.app_origin.rstrip("/"):
        raise AppError(
            status_code=403,
            code="CSRF_FAILED",
            title="Origin check failed",
            detail="The request origin is not allowed.",
        )

    site = request.headers.get("Sec-Fetch-Site")
    if site is not None and site not in {"same-origin", "none"}:
        raise AppError(
            status_code=403,
            code="CSRF_FAILED",
            title="Fetch metadata check failed",
            detail="The request must originate from the app.",
        )


async def require_csrf(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    token = request.headers.get("X-CSRF-Token")
    if token is None or not compare_digest(token, principal.csrf_token):
        raise AppError(
            status_code=403,
            code="CSRF_FAILED",
            title="CSRF check failed",
            detail="A valid X-CSRF-Token header is required for this request.",
        )

    await require_same_origin(request, settings)


def client_ip(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


async def login_rate_limit(request: Request) -> None:
    rate_limiter.hit(
        f"login:{client_ip(request)}",
        limit=LOGIN_ATTEMPTS,
        window_seconds=LOGIN_WINDOW_SECONDS,
        detail="Too many login attempts. Try again shortly.",
    )


def _unauthenticated() -> AppError:
    return AppError(
        status_code=401,
        code="UNAUTHENTICATED",
        title="Not signed in",
        detail="Sign in to continue.",
    )


PrincipalDep = Annotated[Principal, Depends(get_principal)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
CsrfDep = Annotated[None, Depends(require_csrf)]
SameOriginDep = Annotated[None, Depends(require_same_origin)]
LoginRateLimitDep = Annotated[None, Depends(login_rate_limit)]
