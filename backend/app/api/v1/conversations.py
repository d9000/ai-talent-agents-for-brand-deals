from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, Query
from sse_starlette.sse import EventSourceResponse

from app.api.deps import CsrfDep, PrincipalDep, SessionDep, SettingsDep
from app.controllers import conversation_controller, event_controller
from app.schemas.conversation import (
    ConversationCreate,
    ConversationCreated,
    ConversationDetail,
    ConversationListResponse,
    DealSheetRead,
    MessageCreate,
    MessageListResponse,
    MessageQueued,
)

router = APIRouter(tags=["conversations"])


@router.post("/conversations", response_model=ConversationCreated, status_code=201)
async def start_conversation(
    payload: ConversationCreate,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
    settings: SettingsDep,
    background_tasks: BackgroundTasks,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ConversationCreated:
    return await conversation_controller.start(
        payload,
        principal,
        session,
        settings,
        background_tasks,
        idempotency_key,
    )


@router.get("/creators/{creator_id}/conversations", response_model=ConversationListResponse)
async def list_inbox(
    creator_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
    filter_name: Annotated[str, Query(alias="filter")] = "inbox",
    limit: int = 50,
    cursor: str | None = None,
) -> ConversationListResponse:
    return await conversation_controller.list_inbox(
        creator_id,
        filter_name,
        limit,
        cursor,
        principal,
        session,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> ConversationDetail:
    return await conversation_controller.get_conversation(conversation_id, principal, session)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessageListResponse,
)
async def list_messages(
    conversation_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
    limit: int = 50,
    cursor: str | None = None,
) -> MessageListResponse:
    return await conversation_controller.list_messages(
        conversation_id,
        limit,
        cursor,
        principal,
        session,
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageQueued,
    status_code=202,
)
async def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    principal: PrincipalDep,
    _csrf: CsrfDep,
    session: SessionDep,
    settings: SettingsDep,
    background_tasks: BackgroundTasks,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> MessageQueued:
    return await conversation_controller.send_message(
        conversation_id,
        payload,
        principal,
        session,
        settings,
        background_tasks,
        idempotency_key,
    )


@router.get(
    "/conversations/{conversation_id}/deal-sheet",
    response_model=DealSheetRead,
)
async def get_deal_sheet(
    conversation_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> DealSheetRead:
    return await conversation_controller.get_deal_sheet(conversation_id, principal, session)


@router.get("/conversations/{conversation_id}/events")
async def stream_events(
    conversation_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> EventSourceResponse:
    return await event_controller.stream(conversation_id, principal, session)
