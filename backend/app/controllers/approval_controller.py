from typing import Any
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.worker import run_agent_turn
from app.config import Settings
from app.entities.auth import Principal
from app.entities.enums import ApprovalDecisionType, ApprovalStatus
from app.lib.idempotency import request_hash
from app.lib.pagination import decode_cursor, encode_cursor
from app.policies.access_policies import require_creator_scope
from app.queries import conversation_queries
from app.schemas.approval import (
    AgreementListResponse,
    AgreementRead,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalListResponse,
    ApprovalRead,
)
from app.types.errors import AppError
from app.workflows import approval_workflows, idempotency_workflows


async def list_approvals(
    creator_id: UUID,
    status: str | None,
    limit: int,
    cursor: str | None,
    principal: Principal,
    session: AsyncSession,
) -> ApprovalListResponse:
    require_creator_scope(principal, creator_id)
    if status is not None and status not in {item.value for item in ApprovalStatus}:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            title="Invalid approval status",
            detail="Use a known approval status.",
        )
    limit = max(1, min(limit, 100))
    offset = decode_cursor(cursor)
    approvals = await conversation_queries.list_approvals(
        session,
        creator_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    next_cursor = encode_cursor(offset + limit) if len(approvals) == limit else None
    items = [await _approval_read(session, approval) for approval in approvals]
    return ApprovalListResponse(items=items, next_cursor=next_cursor)


async def get_approval(
    approval_id: UUID,
    principal: Principal,
    session: AsyncSession,
) -> ApprovalRead:
    approval = await _approval(session, approval_id)
    await _require_scope_for_approval(session, principal, approval)
    return await _approval_read(session, approval)


async def decide(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    principal: Principal,
    session: AsyncSession,
    settings: Settings,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = None,
) -> ApprovalDecisionResponse:
    approval = await _approval(session, approval_id)
    await _require_scope_for_approval(session, principal, approval)
    payload_hash = request_hash(payload.model_dump(mode="json"))
    scope = f"approvals.decision:{approval_id}"
    if idempotency_key:
        stored = await idempotency_workflows.replay(
            session,
            scope=scope,
            key=idempotency_key,
            payload_hash=payload_hash,
        )
        if stored is not None:
            return ApprovalDecisionResponse.model_validate(stored)

    result = await approval_workflows.decide(
        session,
        approval_id,
        ApprovalDecisionType(payload.decision),
        payload.free_text,
        settings=settings,
    )
    background_tasks.add_task(
        run_agent_turn,
        result.conversation_id,
        result.agent_run_id,
    )
    updated = await _approval(session, result.approval_id)
    response = ApprovalDecisionResponse(
        approval=await _approval_read(session, updated),
        conversation_status=result.conversation_status,
    )
    if idempotency_key:
        await idempotency_workflows.remember(
            session,
            scope=scope,
            key=idempotency_key,
            payload_hash=payload_hash,
            status=200,
            response_body=response.model_dump(mode="json"),
        )
    return response


async def list_agreements(
    creator_id: UUID,
    limit: int,
    cursor: str | None,
    principal: Principal,
    session: AsyncSession,
) -> AgreementListResponse:
    require_creator_scope(principal, creator_id)
    limit = max(1, min(limit, 100))
    offset = decode_cursor(cursor)
    agreements = await conversation_queries.list_agreements(
        session,
        creator_id,
        limit=limit,
        offset=offset,
    )
    next_cursor = encode_cursor(offset + limit) if len(agreements) == limit else None
    items = [await _agreement_read(session, agreement) for agreement in agreements]
    return AgreementListResponse(items=items, next_cursor=next_cursor)


async def get_agreement(
    agreement_id: UUID,
    principal: Principal,
    session: AsyncSession,
) -> AgreementRead:
    agreement = await conversation_queries.get_agreement(session, agreement_id)
    if agreement is None:
        raise _not_found()
    conversation = await conversation_queries.get_conversation(
        session,
        agreement.conversation_id,
    )
    if conversation is None:
        raise _not_found()
    require_creator_scope(principal, conversation.creator_id)
    return await _agreement_read(session, agreement)


async def _approval(session: AsyncSession, approval_id: UUID) -> Any:
    approval = await conversation_queries.get_approval(session, approval_id)
    if approval is None:
        raise _not_found()
    return approval


async def _require_scope_for_approval(
    session: AsyncSession,
    principal: Principal,
    approval: Any,
) -> None:
    conversation = await conversation_queries.get_conversation(
        session,
        approval.conversation_id,
    )
    if conversation is None:
        raise _not_found()
    require_creator_scope(principal, conversation.creator_id)


async def _approval_read(session: AsyncSession, approval: Any) -> ApprovalRead:
    return ApprovalRead(
        id=approval.id,
        conversation_id=approval.conversation_id,
        brand_name=await _brand_name(session, approval.conversation_id),
        reason_code=approval.reason_code,
        proposed_terms=approval.proposed_terms,
        terms_hash=approval.terms_hash,
        status=approval.status,
        agent_recommendation=approval.agent_recommendation,
        created_at=approval.created_at,
        resolved_at=approval.resolved_at,
    )


async def _agreement_read(session: AsyncSession, agreement: Any) -> AgreementRead:
    return AgreementRead(
        id=agreement.id,
        conversation_id=agreement.conversation_id,
        brand_name=await _brand_name(session, agreement.conversation_id),
        version=agreement.version,
        terms=agreement.terms,
        terms_hash=agreement.terms_hash,
        total=agreement.total,
        currency=agreement.currency,
        first_offer_total=agreement.first_offer_total,
        uplift_ratio=float(agreement.uplift_ratio),
        status=agreement.status,
        created_at=agreement.created_at,
    )


async def _brand_name(session: AsyncSession, conversation_id: Any) -> str:
    conversation = await conversation_queries.get_conversation(session, conversation_id)
    if conversation is None:
        return "Unknown brand"
    brand = await conversation_queries.get_brand(session, conversation.brand_id)
    return brand.name if brand is not None else "Unknown brand"


def _not_found() -> AppError:
    return AppError(
        status_code=404,
        code="NOT_FOUND",
        title="Resource not found",
        detail="That resource is not visible.",
    )
