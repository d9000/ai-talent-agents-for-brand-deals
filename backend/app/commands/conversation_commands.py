from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AgentRun,
    Brand,
    Conversation,
    DealSheet,
    DealSheetVersion,
    Message,
)
from app.entities.enums import AgentRunStatus, ConversationStatus, DealSheetStatus, MessageAuthor


async def create_brand(
    session: AsyncSession,
    name: str,
    domain: str | None = None,
) -> Brand:
    brand = Brand(name=name, domain=domain)
    session.add(brand)
    await session.flush()
    return brand


async def create_conversation(
    session: AsyncSession,
    *,
    creator_id: UUID,
    brand_id: UUID,
    status: ConversationStatus = ConversationStatus.NEW,
) -> Conversation:
    conversation = Conversation(
        creator_id=creator_id,
        brand_id=brand_id,
        status=status.value,
        currency="USD",
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def create_message(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    author: MessageAuthor,
    body: str,
    client_message_id: str | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation_id,
        author=author.value,
        body=body,
        client_message_id=client_message_id,
    )
    session.add(message)
    await session.flush()
    return message


async def create_deal_sheet(
    session: AsyncSession,
    conversation_id: UUID,
) -> DealSheet:
    deal_sheet = DealSheet(
        conversation_id=conversation_id,
        current_version=1,
        status=DealSheetStatus.DRAFT.value,
    )
    session.add(deal_sheet)
    await session.flush()
    return deal_sheet


async def create_empty_deal_sheet_version(
    session: AsyncSession,
    deal_sheet_id: UUID,
    *,
    rate_card_version: int = 1,
) -> DealSheetVersion:
    version = DealSheetVersion(
        deal_sheet_id=deal_sheet_id,
        version=1,
        terms={},
        subtotal=Decimal("0.00"),
        discount=Decimal("0.00"),
        usage_fee=Decimal("0.00"),
        exclusivity_fee=Decimal("0.00"),
        total=Decimal("0.00"),
        usage_days=0,
        exclusivity_days=0,
        currency="USD",
        rate_card_version=rate_card_version,
        created_by="system",
    )
    session.add(version)
    await session.flush()
    return version


async def create_agent_run(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    inbound_message_id: UUID,
    provider: str,
    model: str,
    effort: str,
) -> AgentRun:
    run = AgentRun(
        conversation_id=conversation_id,
        inbound_message_id=inbound_message_id,
        provider=provider,
        model=model,
        effort=effort,
        status=AgentRunStatus.RUNNING.value,
    )
    session.add(run)
    await session.flush()
    return run
