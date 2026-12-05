from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header

from app.api.deps import CsrfDep, PrincipalDep, SessionDep, SettingsDep
from app.controllers import approval_controller
from app.schemas.approval import (
    AgreementListResponse,
    AgreementRead,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalListResponse,
    ApprovalRead,
)

router = APIRouter(tags=["approvals"])


@router.get(
    "/creators/{creator_id}/approvals",
    response_model=ApprovalListResponse,
)
async def list_approvals(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
    status: str | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> ApprovalListResponse:
    return await approval_controller.list_approvals(
        creator_id,
        status,
        limit,
        cursor,
        principal,
        session,
    )


@router.get("/approvals/{approval_id}", response_model=ApprovalRead)
async def get_approval(
    approval_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> ApprovalRead:
    return await approval_controller.get_approval(approval_id, principal, session)


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=ApprovalDecisionResponse,
)
async def decide_approval(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
    settings: SettingsDep,
    background_tasks: BackgroundTasks,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ApprovalDecisionResponse:
    return await approval_controller.decide(
        approval_id,
        payload,
        principal,
        session,
        settings,
        background_tasks,
        idempotency_key,
    )


@router.get(
    "/creators/{creator_id}/agreements",
    response_model=AgreementListResponse,
)
async def list_agreements(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
    limit: int = 50,
    cursor: str | None = None,
) -> AgreementListResponse:
    return await approval_controller.list_agreements(
        creator_id,
        limit,
        cursor,
        principal,
        session,
    )


@router.get("/agreements/{agreement_id}", response_model=AgreementRead)
async def get_agreement(
    agreement_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> AgreementRead:
    return await approval_controller.get_agreement(agreement_id, principal, session)
