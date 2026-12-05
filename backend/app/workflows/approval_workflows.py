from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import approval_commands, conversation_commands
from app.config import Settings
from app.entities.enums import ApprovalDecisionType, ApprovalStatus, MessageAuthor
from app.lib.audit import audit
from app.queries import conversation_queries
from app.types.errors import AppError


@dataclass(frozen=True, slots=True)
class ApprovalDecisionResult:
    approval_id: UUID
    conversation_status: str
    conversation_id: UUID
    agent_run_id: UUID
    agent_message_id: UUID


async def decide(
    session: AsyncSession,
    approval_id: UUID,
    decision: ApprovalDecisionType,
    free_text: str | None,
    *,
    settings: Settings,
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
    resume_message = await conversation_commands.create_message(
        session,
        conversation_id=approval.conversation_id,
        author=MessageAuthor.CREATOR,
        body=_resume_body(decision, free_text),
        client_message_id=f"approval-resume:{approval.id}",
    )
    resume_run = await conversation_commands.create_agent_run(
        session,
        conversation_id=approval.conversation_id,
        inbound_message_id=resume_message.id,
        provider=settings.llm_primary_provider,
        model=settings.llm_primary_model or "unconfigured",
        effort=settings.llm_primary_effort,
    )
    conversation.last_message_at = resolved_at
    await session.commit()
    audit(
        "approval.decided",
        actor="creator",
        entity_type="approval",
        entity_id=str(approval.id),
        conversation_id=str(approval.conversation_id),
        decision=decision.value,
        agent_run_id=str(resume_run.id),
    )
    return ApprovalDecisionResult(
        approval_id=approval.id,
        conversation_status=conversation.status,
        conversation_id=approval.conversation_id,
        agent_run_id=resume_run.id,
        agent_message_id=resume_message.id,
    )


def _resume_body(decision: ApprovalDecisionType, free_text: str | None) -> str:
    if decision is ApprovalDecisionType.APPROVE:
        return "I approve these terms. Please confirm the deal and record the agreement."
    if decision is ApprovalDecisionType.REJECT:
        return (
            "I cannot approve these terms. Do not accept them; "
            "tell the brand we need to change the offer."
        )
    instruction = free_text.strip() if free_text and free_text.strip() else "use your judgment"
    return f"I reviewed this and want to instruct you: {instruction} within my rules."
