from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Approval, ApprovalDecision
from app.entities.enums import ActorType, ApprovalDecisionType, ApprovalReasonCode, ApprovalStatus


async def resolve_approval(
    session: AsyncSession,
    approval: Approval,
    status: ApprovalStatus,
    resolved_at: datetime,
) -> None:
    approval.status = status.value
    approval.resolved_at = resolved_at
    await session.flush()


async def create_decision(
    session: AsyncSession,
    *,
    approval_id: UUID,
    decision: ApprovalDecisionType,
    free_text: str | None,
) -> ApprovalDecision:
    row = ApprovalDecision(
        approval_id=approval_id,
        decision=decision.value,
        free_text=free_text,
        created_by=ActorType.CREATOR.value,
    )
    session.add(row)
    await session.flush()
    return row


async def create_approval(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    reason_code: ApprovalReasonCode,
    proposed_terms: dict[str, Any],
    terms_hash: str,
    agent_recommendation: str,
) -> Approval:
    row = Approval(
        conversation_id=conversation_id,
        reason_code=reason_code.value,
        proposed_terms=proposed_terms,
        terms_hash=terms_hash,
        status=ApprovalStatus.PENDING.value,
        agent_recommendation=agent_recommendation,
    )
    session.add(row)
    await session.flush()
    return row
