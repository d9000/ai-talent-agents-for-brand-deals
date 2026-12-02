from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import approval_commands
from app.entities.enums import ApprovalDecisionType, ApprovalStatus
from app.lib.audit import audit
from app.queries import conversation_queries
from app.types.errors import AppError


@dataclass(frozen=True, slots=True)
class ApprovalDecisionResult:
    approval_id: UUID
    conversation_status: str


async def decide(
    session: AsyncSession,
    approval_id: UUID,
    decision: ApprovalDecisionType,
    free_text: str | None,
) -> ApprovalDecisionResult:
    approval = await conversation_queries.get_approval(session, approval_id)
    if approval is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Approval not found",
            detail="That approval is not visible.",
        )
    if approval.status != ApprovalStatus.PENDING.value:
        raise AppError(
            status_code=409,
            code="BUSINESS_RULE_VIOLATION",
            title="Approval already resolved",
            detail="This approval has already been decided.",
        )

    conversation = await conversation_queries.get_conversation(
        session,
        approval.conversation_id,
    )
    if conversation is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Conversation not found",
            detail="That conversation is not visible.",
        )

    resolved_at = datetime.now(tz=UTC)
    status = (
        ApprovalStatus.REJECTED
        if decision is ApprovalDecisionType.REJECT
        else ApprovalStatus.APPROVED
    )
    await approval_commands.resolve_approval(session, approval, status, resolved_at)
    await approval_commands.create_decision(
        session,
        approval_id=approval.id,
        decision=decision,
        free_text=free_text,
    )
    await session.commit()
    audit(
        "approval.decided",
        actor="creator",
        entity_type="approval",
        entity_id=str(approval.id),
        conversation_id=str(approval.conversation_id),
        decision=decision.value,
    )
    return ApprovalDecisionResult(
        approval_id=approval.id,
        conversation_status=conversation.status,
    )
