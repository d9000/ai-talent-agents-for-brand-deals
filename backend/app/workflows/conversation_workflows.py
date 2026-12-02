from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import conversation_commands
from app.config import Settings
from app.entities.enums import MessageAuthor
from app.lib.audit import audit
from app.queries import conversation_queries, creator_queries
from app.types.errors import AppError


@dataclass(frozen=True, slots=True)
class StartConversationResult:
    conversation_id: UUID
    status: str
    creator_id: UUID
    brand_id: UUID
    brand_name: str
    agent_run_id: UUID


@dataclass(frozen=True, slots=True)
class SendMessageResult:
    message_id: UUID
    agent_run_id: UUID
    status: str
    created: bool


async def start_conversation(
    session: AsyncSession,
    settings: Settings,
    *,
    creator_id: UUID,
    brand_name: str,
    body: str,
    client_message_id: str | None,
) -> StartConversationResult:
    creator = await creator_queries.get_creator(session, creator_id)
    if creator is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Creator not found",
            detail="That creator is not available.",
        )

    brand = await conversation_queries.get_brand_by_name(session, brand_name)
    if brand is None:
        brand = await conversation_commands.create_brand(session, brand_name)

    conversation = await conversation_commands.create_conversation(
        session,
        creator_id=creator.id,
        brand_id=brand.id,
    )
    message = await conversation_commands.create_message(
        session,
        conversation_id=conversation.id,
        author=MessageAuthor.BRAND,
        body=body,
        client_message_id=client_message_id,
    )
    conversation.last_message_at = datetime.now(tz=UTC)

    deal_sheet = await conversation_commands.create_deal_sheet(session, conversation.id)
    rate_card = await creator_queries.get_current_rate_card(session, creator.id)
    await conversation_commands.create_empty_deal_sheet_version(
        session,
        deal_sheet.id,
        rate_card_version=rate_card.version if rate_card is not None else 1,
    )
    run = await conversation_commands.create_agent_run(
        session,
        conversation_id=conversation.id,
        inbound_message_id=message.id,
        provider=settings.llm_primary_provider,
        model=settings.llm_primary_model or "unconfigured",
        effort=settings.llm_primary_effort,
    )
    await session.commit()
    audit(
        "conversation.created",
        actor="brand",
        entity_type="conversation",
        entity_id=str(conversation.id),
        creator_id=str(creator.id),
    )

    return StartConversationResult(
        conversation_id=conversation.id,
        status=conversation.status,
        creator_id=creator.id,
        brand_id=brand.id,
        brand_name=brand.name,
        agent_run_id=run.id,
    )


async def send_message(
    session: AsyncSession,
    settings: Settings,
    *,
    conversation_id: UUID,
    body: str,
    client_message_id: str | None,
) -> SendMessageResult:
    conversation = await conversation_queries.get_conversation(session, conversation_id)
    if conversation is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Conversation not found",
            detail="That conversation is not visible.",
        )

    if client_message_id is not None:
        existing = await conversation_queries.get_message_by_client_id(
            session,
            conversation_id,
            client_message_id,
        )
        if existing is not None:
            run = await conversation_queries.get_agent_run_by_inbound_message(
                session,
                existing.id,
            )
            if run is not None:
                return SendMessageResult(
                    message_id=existing.id,
                    agent_run_id=run.id,
                    status=run.status,
                    created=False,
                )

    try:
        message = await conversation_commands.create_message(
            session,
            conversation_id=conversation_id,
            author=MessageAuthor.BRAND,
            body=body,
            client_message_id=client_message_id,
        )
        run = await conversation_commands.create_agent_run(
            session,
            conversation_id=conversation_id,
            inbound_message_id=message.id,
            provider=settings.llm_primary_provider,
            model=settings.llm_primary_model or "unconfigured",
            effort=settings.llm_primary_effort,
        )
        conversation.last_message_at = datetime.now(tz=UTC)
        await session.commit()
        audit(
            "message.inbound",
            actor="brand",
            entity_type="message",
            entity_id=str(message.id),
            conversation_id=str(conversation_id),
        )
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            status_code=409,
            code="IDEMPOTENCY_CONFLICT",
            title="Duplicate message",
            detail="That client message id was already used.",
        ) from exc

    return SendMessageResult(
        message_id=message.id,
        agent_run_id=run.id,
        status=run.status,
        created=True,
    )
