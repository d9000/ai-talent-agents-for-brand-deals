from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AgentRun,
    Agreement,
    Approval,
    ApprovalDecision,
    Brand,
    Conversation,
    DealLineItem,
    DealSheet,
    DealSheetVersion,
    Message,
)
from app.entities.enums import ConversationStatus


async def get_brand(session: AsyncSession, brand_id: UUID) -> Brand | None:
    return await session.get(Brand, brand_id)


async def get_brand_by_name(session: AsyncSession, name: str) -> Brand | None:
    return await session.scalar(select(Brand).where(Brand.name == name))


async def get_conversation(
    session: AsyncSession,
    conversation_id: UUID,
) -> Conversation | None:
    return await session.get(Conversation, conversation_id)


async def list_conversations(
    session: AsyncSession,
    creator_id: UUID,
    *,
    filter_name: str,
    limit: int,
    offset: int,
) -> Sequence[Conversation]:
    stmt = select(Conversation).where(Conversation.creator_id == creator_id)
    if filter_name == "inbox":
        stmt = stmt.where(Conversation.status != ConversationStatus.FILTERED.value)
    elif filter_name == "filtered":
        stmt = stmt.where(Conversation.status == ConversationStatus.FILTERED.value)
    stmt = (
        stmt.order_by(
            Conversation.priority_score.desc(),
            Conversation.last_message_at.desc().nullslast(),
        )
        .limit(limit)
        .offset(offset)
    )
    return (await session.scalars(stmt)).all()


async def list_messages(
    session: AsyncSession,
    conversation_id: UUID,
    *,
    limit: int,
    offset: int,
) -> Sequence[Message]:
    return (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, _visible_message())
            .order_by(Message.created_at, Message.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()


async def get_last_message(
    session: AsyncSession,
    conversation_id: UUID,
) -> Message | None:
    return await session.scalar(
        select(Message)
        .where(Message.conversation_id == conversation_id, _visible_message())
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )


def _visible_message() -> ColumnElement[bool]:
    return and_(
        Message.client_message_id.is_(None)
        | ~Message.client_message_id.like("approval-decision:%")
        & ~Message.client_message_id.like("approval-resume:%")
    )


async def get_message_by_client_id(
    session: AsyncSession,
    conversation_id: UUID,
    client_message_id: str,
) -> Message | None:
    return await session.scalar(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.client_message_id == client_message_id,
        )
    )


async def get_agent_run_by_inbound_message(
    session: AsyncSession,
    inbound_message_id: UUID,
) -> AgentRun | None:
    return await session.scalar(
        select(AgentRun).where(AgentRun.inbound_message_id == inbound_message_id)
    )


async def get_agent_run(session: AsyncSession, run_id: UUID) -> AgentRun | None:
    return await session.get(AgentRun, run_id)


async def list_running_agent_runs(session: AsyncSession) -> Sequence[AgentRun]:
    return (
        await session.scalars(
            select(AgentRun).where(AgentRun.status == "running").order_by(AgentRun.started_at)
        )
    ).all()


async def get_message(session: AsyncSession, message_id: UUID) -> Message | None:
    return await session.get(Message, message_id)


async def get_pending_approval(
    session: AsyncSession,
    conversation_id: UUID,
) -> Approval | None:
    return await session.scalar(
        select(Approval)
        .where(
            Approval.conversation_id == conversation_id,
            Approval.status == "pending",
        )
        .order_by(Approval.created_at.desc())
        .limit(1)
    )


async def get_latest_approval(
    session: AsyncSession,
    conversation_id: UUID,
) -> Approval | None:
    return await session.scalar(
        select(Approval)
        .where(Approval.conversation_id == conversation_id)
        .order_by(Approval.created_at.desc())
        .limit(1)
    )


async def get_approval_decision(
    session: AsyncSession,
    approval_id: UUID,
) -> ApprovalDecision | None:
    return await session.scalar(
        select(ApprovalDecision)
        .where(ApprovalDecision.approval_id == approval_id)
        .order_by(ApprovalDecision.created_at.desc())
        .limit(1)
    )


async def get_latest_agreement(
    session: AsyncSession,
    conversation_id: UUID,
) -> Agreement | None:
    return await session.scalar(
        select(Agreement)
        .where(Agreement.conversation_id == conversation_id)
        .order_by(Agreement.version.desc())
        .limit(1)
    )


async def get_max_agreement_version(
    session: AsyncSession,
    conversation_id: UUID,
) -> int:
    value = await session.scalar(
        select(func.max(Agreement.version)).where(Agreement.conversation_id == conversation_id)
    )
    return int(value or 0)


async def get_deal_sheet(
    session: AsyncSession,
    conversation_id: UUID,
) -> DealSheet | None:
    return await session.scalar(
        select(DealSheet).where(DealSheet.conversation_id == conversation_id)
    )


async def get_deal_sheet_version(
    session: AsyncSession,
    deal_sheet_id: UUID,
    version: int,
) -> DealSheetVersion | None:
    return await session.scalar(
        select(DealSheetVersion).where(
            DealSheetVersion.deal_sheet_id == deal_sheet_id,
            DealSheetVersion.version == version,
        )
    )


async def list_deal_sheet_versions(
    session: AsyncSession,
    deal_sheet_id: UUID,
) -> Sequence[DealSheetVersion]:
    return (
        await session.scalars(
            select(DealSheetVersion)
            .where(DealSheetVersion.deal_sheet_id == deal_sheet_id)
            .order_by(DealSheetVersion.version.desc())
        )
    ).all()


async def list_deal_line_items(
    session: AsyncSession,
    deal_sheet_version_id: UUID,
) -> Sequence[DealLineItem]:
    return (
        await session.scalars(
            select(DealLineItem)
            .where(DealLineItem.deal_sheet_version_id == deal_sheet_version_id)
            .order_by(DealLineItem.position)
        )
    ).all()


async def get_approval(session: AsyncSession, approval_id: UUID) -> Approval | None:
    return await session.get(Approval, approval_id)


async def list_approvals(
    session: AsyncSession,
    creator_id: UUID,
    *,
    status: str | None,
    limit: int,
    offset: int,
) -> Sequence[Approval]:
    stmt = (
        select(Approval)
        .join(Conversation, Conversation.id == Approval.conversation_id)
        .where(Conversation.creator_id == creator_id)
    )
    if status is not None:
        stmt = stmt.where(Approval.status == status)
    stmt = stmt.order_by(Approval.created_at.desc()).limit(limit).offset(offset)
    return (await session.scalars(stmt)).all()


async def get_agreement(session: AsyncSession, agreement_id: UUID) -> Agreement | None:
    return await session.get(Agreement, agreement_id)


async def list_agreements(
    session: AsyncSession,
    creator_id: UUID,
    *,
    limit: int,
    offset: int,
) -> Sequence[Agreement]:
    stmt = (
        select(Agreement)
        .join(Conversation, Conversation.id == Agreement.conversation_id)
        .where(Conversation.creator_id == creator_id)
        .order_by(Agreement.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return (await session.scalars(stmt)).all()
