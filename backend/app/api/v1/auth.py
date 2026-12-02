from fastapi import APIRouter, Request, Response

from app.api.deps import (
    CsrfDep,
    LoginRateLimitDep,
    PrincipalDep,
    SameOriginDep,
    SessionDep,
    SettingsDep,
    client_ip,
)
from app.controllers import auth_controller
from app.schemas.auth import ActingAsRequest, AuthContextResponse, LoginRequest, StatusResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthContextResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    _origin: SameOriginDep,
    _rate_limit: LoginRateLimitDep,
) -> AuthContextResponse:
    return await auth_controller.login(
        payload,
        response,
        session,
        settings,
        user_agent=(request.headers.get("User-Agent") or "")[:512] or None,
        ip=client_ip(request),
    )


@router.post("/logout", response_model=StatusResponse)
async def logout(
    principal: PrincipalDep,
    _csrf: CsrfDep,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> StatusResponse:
    return await auth_controller.logout(principal, response, session, settings)


@router.get("/me", response_model=AuthContextResponse)
async def me(principal: PrincipalDep) -> AuthContextResponse:
    return auth_controller.me(principal)


@router.post("/acting-as", response_model=AuthContextResponse)
async def acting_as(
    payload: ActingAsRequest,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
) -> AuthContextResponse:
    return await auth_controller.acting_as(payload, principal, session)
