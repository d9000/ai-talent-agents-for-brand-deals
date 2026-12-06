from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AgentRun,
    Brand,
    Conversation,
    DealLineItem,
    DealSheet,
    DealSheetVersion,
    Message,
)
from app.entities.deal import Quote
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
    provider: str | None = None,
    model: str | None = None,
    fallback_used: bool = False,
    message_id: UUID | None = None,
) -> Message:
    message = Message(
        id=message_id,
        conversation_id=conversation_id,
        author=author.value,
        body=body,
        client_message_id=client_message_id,
        provider=provider,
        model=model,
        fallback_used=fallback_used,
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


async def create_quoted_version(
    session: AsyncSession,
    *,
    deal_sheet_id: UUID,
    version: int,
    terms: dict[str, Any],
    quote: Quote,
    currency: str,
) -> DealSheetVersion:
    row = DealSheetVersion(
        deal_sheet_id=deal_sheet_id,
        version=version,
        terms=terms,
        subtotal=quote.subtotal,
        discount=quote.discount,
        usage_fee=quote.usage_fee,
        exclusivity_fee=quote.exclusivity_fee,
        total=quote.total,
        usage_days=quote.usage_days,
        exclusivity_days=quote.exclusivity_days,
        currency=currency,
        rate_card_version=quote.rate_card_version,
        created_by="agent",
    )
    session.add(row)
    await session.flush()
    for position, line in enumerate(quote.lines):
        session.add(
            DealLineItem(
                deal_sheet_version_id=row.id,
                kind=line.kind.value,
                quantity=line.quantity,
                list_price=line.list_price,
                floor_price=line.floor_price,
                discount=Decimal("0.00"),
                line_total=line.line_total,
                position=position,
            )
        )
    await session.flush()
    return row


async def update_deal_sheet(
    session: AsyncSession,
    deal_sheet: DealSheet,
    *,
    current_version: int,
    status: DealSheetStatus,
) -> None:
    deal_sheet.current_version = current_version
    deal_sheet.status = status.value
    await session.flush()


async def update_conversation(
    session: AsyncSession,
    conversation: Conversation,
    *,
    status: ConversationStatus,
    current_offer_total: Decimal | None = None,
    first_offer_total: Decimal | None = None,
    needs_attention: bool = False,
    filtered_reason: str | None = None,
    last_message_at: datetime | None = None,
    priority_score: Decimal | None = None,
) -> None:
    conversation.status = status.value
    conversation.needs_attention = needs_attention
    conversation.filtered_reason = filtered_reason
    if priority_score is not None:
        conversation.priority_score = priority_score
    if current_offer_total is not None:
        conversation.current_offer_total = current_offer_total
    if conversation.first_offer_total is None and (
        first_offer_total is not None or current_offer_total is not None
    ):
        conversation.first_offer_total = first_offer_total or current_offer_total
    if last_message_at is not None:
        conversation.last_message_at = last_message_at
    await session.flush()
