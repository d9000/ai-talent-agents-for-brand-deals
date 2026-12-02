from typing import Any
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.worker import run_agent_turn
from app.config import Settings
from app.entities.auth import Principal
from app.lib.idempotency import request_hash
from app.lib.pagination import decode_cursor, encode_cursor
from app.lib.rate_limit import (
    AGENT_RUNS,
    AGENT_WINDOW_SECONDS,
    CONVERSATION_CREATES,
    CONVERSATION_WINDOW_SECONDS,
    MESSAGE_SENDS,
    MESSAGE_WINDOW_SECONDS,
    rate_limiter,
)
from app.policies.access_policies import (
    can_see_floor,
    can_view_conversation,
    require_brand,
    require_creator_or_brand_for_creator,
)
from app.queries import conversation_queries
from app.schemas.conversation import (
    BrandRead,
    ConversationCreate,
    ConversationCreated,
    ConversationDetail,
    ConversationListResponse,
    ConversationSummary,
    DealLineRead,
    DealSheetRead,
    DealSheetSummary,
    DealSheetVersionRead,
    MessageCreate,
    MessageListResponse,
    MessageQueued,
    MessageRead,
)
from app.types.errors import AppError
from app.workflows import conversation_workflows, idempotency_workflows

FILTERS = {"inbox", "filtered", "all"}


async def start(
    payload: ConversationCreate,
    principal: Principal,
    session: AsyncSession,
    settings: Settings,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = None,
) -> ConversationCreated:
    require_brand(principal)
    rate_limiter.hit(
        f"conversation-create:{principal.session_id}",
        limit=CONVERSATION_CREATES,
        window_seconds=CONVERSATION_WINDOW_SECONDS,
        detail="Conversation creation limit reached. Try again later.",
    )
    rate_limiter.hit(
        f"agent-run:{principal.session_id}",
        limit=AGENT_RUNS,
        window_seconds=AGENT_WINDOW_SECONDS,
        detail="Agent run limit reached. Try again shortly.",
    )
    payload_hash = request_hash(payload.model_dump(mode="json"))
    if idempotency_key:
        stored = await idempotency_workflows.replay(
            session,
            scope="conversations.create",
            key=idempotency_key,
            payload_hash=payload_hash,
        )
        if stored is not None:
            return ConversationCreated.model_validate(stored)

    result = await conversation_workflows.start_conversation(
        session,
        settings,
        creator_id=payload.creator_id,
        brand_name=payload.brand_name,
        body=payload.message,
        client_message_id=payload.client_message_id,
    )
    response = ConversationCreated(
        conversation_id=result.conversation_id,
        status=result.status,
        creator_id=result.creator_id,
        brand=BrandRead(id=result.brand_id, name=result.brand_name),
        events_url=f"/api/v1/conversations/{result.conversation_id}/events",
    )
    if idempotency_key:
        await idempotency_workflows.remember(
            session,
            scope="conversations.create",
            key=idempotency_key,
            payload_hash=payload_hash,
            status=201,
            response_body=response.model_dump(mode="json"),
        )
    background_tasks.add_task(
        run_agent_turn,
        result.conversation_id,
        result.agent_run_id,
    )
    return response


async def list_inbox(
    creator_id: UUID,
    filter_name: str,
    limit: int,
    cursor: str | None,
    principal: Principal,
    session: AsyncSession,
) -> ConversationListResponse:
    require_creator_or_brand_for_creator(principal, creator_id)
    if filter_name not in FILTERS:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            title="Invalid filter",
            detail="Use inbox, filtered, or all.",
        )
    limit = max(1, min(limit, 100))
    offset = decode_cursor(cursor)
    conversations = await conversation_queries.list_conversations(
        session,
        creator_id,
        filter_name=filter_name,
        limit=limit,
        offset=offset,
    )
    items: list[ConversationSummary] = []
    for conversation in conversations:
        brand = await conversation_queries.get_brand(session, conversation.brand_id)
        last_message = await conversation_queries.get_last_message(session, conversation.id)
        preview = last_message.body.strip().replace("\n", " ") if last_message is not None else None
        items.append(
            ConversationSummary(
                conversation_id=conversation.id,
                brand_name=brand.name if brand is not None else "Unknown brand",
                status=conversation.status,
                current_offer=conversation.current_offer_total,
                currency=conversation.currency,
                priority_score=float(conversation.priority_score),
                needs_attention=conversation.needs_attention,
                last_message_at=conversation.last_message_at,
                last_message_preview=preview[:160] if preview else None,
                last_message_author=last_message.author if last_message is not None else None,
            )
        )
    next_cursor = encode_cursor(offset + limit) if len(conversations) == limit else None
    return ConversationListResponse(items=items, next_cursor=next_cursor)


async def get_conversation(
    conversation_id: UUID,
    principal: Principal,
    session: AsyncSession,
) -> ConversationDetail:
    conversation = await _conversation(session, conversation_id, principal)
    brand = await conversation_queries.get_brand(session, conversation.brand_id)
    deal_sheet = await conversation_queries.get_deal_sheet(session, conversation.id)
    summary: DealSheetSummary | None = None
    if deal_sheet is not None:
        version = await conversation_queries.get_deal_sheet_version(
            session,
            deal_sheet.id,
            deal_sheet.current_version,
        )
        if version is not None:
            summary = DealSheetSummary(
                version=version.version,
                status=deal_sheet.status,
                total=version.total,
            )
    return ConversationDetail(
        conversation_id=conversation.id,
        creator_id=conversation.creator_id,
        brand=BrandRead(
            id=brand.id if brand is not None else conversation.brand_id,
            name=brand.name if brand is not None else "Unknown brand",
        ),
        status=conversation.status,
        current_offer=conversation.current_offer_total,
        currency=conversation.currency,
        priority_score=conversation.priority_score,
        needs_attention=conversation.needs_attention,
        filtered_reason=conversation.filtered_reason,
        last_message_at=conversation.last_message_at,
        deal_sheet=summary,
    )


async def list_messages(
    conversation_id: UUID,
    limit: int,
    cursor: str | None,
    principal: Principal,
    session: AsyncSession,
) -> MessageListResponse:
    await _conversation(session, conversation_id, principal)
    limit = max(1, min(limit, 100))
    offset = decode_cursor(cursor)
    messages = await conversation_queries.list_messages(
        session,
        conversation_id,
        limit=limit,
        offset=offset,
    )
    next_cursor = encode_cursor(offset + limit) if len(messages) == limit else None
    return MessageListResponse(
        items=[_message_read(message) for message in messages],
        next_cursor=next_cursor,
    )


async def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    principal: Principal,
    session: AsyncSession,
    settings: Settings,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = None,
) -> MessageQueued:
    require_brand(principal)
    rate_limiter.hit(
        f"message:{principal.session_id}",
        limit=MESSAGE_SENDS,
        window_seconds=MESSAGE_WINDOW_SECONDS,
        detail="Message limit reached. Try again shortly.",
    )
    rate_limiter.hit(
        f"agent-run:{principal.session_id}",
        limit=AGENT_RUNS,
        window_seconds=AGENT_WINDOW_SECONDS,
        detail="Agent run limit reached. Try again shortly.",
    )
    payload_hash = request_hash(payload.model_dump(mode="json"))
    scope = f"conversations.messages:{conversation_id}"
    if idempotency_key:
        stored = await idempotency_workflows.replay(
            session,
            scope=scope,
            key=idempotency_key,
            payload_hash=payload_hash,
        )
        if stored is not None:
            return MessageQueued.model_validate(stored)

    result = await conversation_workflows.send_message(
        session,
        settings,
        conversation_id=conversation_id,
        body=payload.body,
        client_message_id=payload.client_message_id,
    )
    response = MessageQueued(
        message_id=result.message_id,
        agent_run_id=result.agent_run_id,
        status="queued",
    )
    if idempotency_key:
        await idempotency_workflows.remember(
            session,
            scope=scope,
            key=idempotency_key,
            payload_hash=payload_hash,
            status=202,
            response_body=response.model_dump(mode="json"),
        )
    if result.created:
        background_tasks.add_task(
            run_agent_turn,
            conversation_id,
            result.agent_run_id,
        )
    return response


async def get_deal_sheet(
    conversation_id: UUID,
    principal: Principal,
    session: AsyncSession,
) -> DealSheetRead:
    await _conversation(session, conversation_id, principal)
    deal_sheet = await conversation_queries.get_deal_sheet(session, conversation_id)
    if deal_sheet is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Deal sheet not found",
            detail="That conversation has no deal sheet.",
        )
    versions = await conversation_queries.list_deal_sheet_versions(session, deal_sheet.id)
    current = next(
        (version for version in versions if version.version == deal_sheet.current_version),
        None,
    )
    if current is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Deal sheet version not found",
            detail="The current deal sheet version is missing.",
        )
    lines = await conversation_queries.list_deal_line_items(session, current.id)
    show_floors = can_see_floor(principal)
    return DealSheetRead(
        conversation_id=conversation_id,
        current_version=deal_sheet.current_version,
        status=deal_sheet.status,
        updated_at=deal_sheet.updated_at,
        current=_version_read(current, deal_sheet.status),
        lines=[
            DealLineRead(
                kind=line.kind,
                quantity=line.quantity,
                list_price=line.list_price,
                floor_price=line.floor_price if show_floors else None,
                discount=line.discount,
                line_total=line.line_total,
                position=line.position,
            )
            for line in lines
        ],
        history=[_version_read(version, deal_sheet.status) for version in versions],
    )


async def _conversation(
    session: AsyncSession,
    conversation_id: UUID,
    principal: Principal,
) -> Any:
    conversation = await conversation_queries.get_conversation(session, conversation_id)
    if conversation is None or not can_view_conversation(principal, conversation.creator_id):
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Conversation not found",
            detail="That conversation is not visible.",
        )
    return conversation


def _message_read(message: Any) -> MessageRead:
    return MessageRead(
        id=message.id,
        author=message.author,
        body=message.body,
        provider=message.provider,
        model=message.model,
        fallback_used=message.fallback_used,
        created_at=message.created_at,
    )


def _version_read(version: Any, status: str) -> DealSheetVersionRead:
    return DealSheetVersionRead(
        version=version.version,
        status=status,
        terms=version.terms,
        subtotal=version.subtotal,
        discount=version.discount,
        usage_fee=version.usage_fee,
        exclusivity_fee=version.exclusivity_fee,
        total=version.total,
        usage_days=version.usage_days,
        exclusivity_days=version.exclusivity_days,
        currency=version.currency,
        rate_card_version=version.rate_card_version,
        created_by=version.created_by,
        created_at=version.created_at,
    )
