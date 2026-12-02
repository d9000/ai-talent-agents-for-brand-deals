import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.entities.auth import Principal
from app.lib.event_bus import event_bus
from app.policies.access_policies import can_view_conversation
from app.queries import conversation_queries
from app.types.errors import AppError


async def stream(
    conversation_id: UUID,
    principal: Principal,
    session: AsyncSession,
) -> EventSourceResponse:
    conversation = await conversation_queries.get_conversation(session, conversation_id)
    if conversation is None or not can_view_conversation(principal, conversation.creator_id):
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Conversation not found",
            detail="That conversation is not visible.",
        )

    initial: dict[str, Any] = {
        "status": conversation.status,
        "priority_score": str(conversation.priority_score),
        "needs_attention": conversation.needs_attention,
    }

    queue, history = event_bus.subscribe(conversation_id)

    async def events() -> AsyncIterator[dict[str, str]]:
        event_id = 0
        try:
            yield {
                "event": "conversation.updated",
                "id": str(event_id),
                "data": json.dumps(initial),
            }
            for event in history:
                event_id = max(event_id, int(event.get("id", event_id)))
                yield {
                    "event": str(event.get("event", "message")),
                    "id": str(event_id),
                    "data": json.dumps(event.get("data", {})),
                }
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    event_id += 1
                    yield {
                        "event": "heartbeat",
                        "id": str(event_id),
                        "data": json.dumps({"timestamp": datetime.now(tz=UTC).isoformat()}),
                    }
                    continue
                event_id = max(event_id, int(event.get("id", event_id + 1)))
                yield {
                    "event": str(event.get("event", "message")),
                    "id": str(event_id),
                    "data": json.dumps(event.get("data", {})),
                }
        finally:
            event_bus.unsubscribe(conversation_id, queue)

    return EventSourceResponse(events(), ping=15)
