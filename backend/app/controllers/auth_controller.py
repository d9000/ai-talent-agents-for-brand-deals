from fastapi import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.entities.auth import Principal
from app.lib.auth_cookies import clear_session_cookie, set_session_cookie
from app.schemas.auth import ActingAsRequest, AuthContextResponse, LoginRequest, StatusResponse
from app.workflows import auth_workflows


async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession,
    settings: Settings,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> AuthContextResponse:
    result = await auth_workflows.login(
        session,
        settings,
        payload.username,
        payload.password,
        user_agent=user_agent,
        ip=ip,
    )
    set_session_cookie(response, result.token, settings)
    return _context_response(result.context)


async def logout(
    principal: Principal,
    response: Response,
    session: AsyncSession,
    settings: Settings,
) -> StatusResponse:
    await auth_workflows.logout(session, principal)
    clear_session_cookie(response, settings)
    return StatusResponse(status="ok")


def me(principal: Principal) -> AuthContextResponse:
    return _context_response(auth_workflows.context_from_principal(principal))


async def acting_as(
    payload: ActingAsRequest,
    principal: Principal,
    session: AsyncSession,
) -> AuthContextResponse:
    context = await auth_workflows.acting_as(
        session,
        principal,
        payload.role,
        payload.creator_id,
    )
    return _context_response(context)


def _context_response(context: auth_workflows.AuthContext) -> AuthContextResponse:
    return AuthContextResponse(
        username=context.username,
        acting_role=context.acting_role,
        acting_creator_id=context.acting_creator_id,
        csrf_token=context.csrf_token,
    )
