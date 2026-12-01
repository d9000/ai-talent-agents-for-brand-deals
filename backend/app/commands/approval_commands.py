from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Approval, ApprovalDecision
from app.entities.enums import ActorType, ApprovalDecisionType, ApprovalStatus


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
