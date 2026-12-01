import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.queries import conversation_queries
from app.types.errors import AppError


async def stream(
    conversation_id: UUID,
    session: AsyncSession,
) -> EventSourceResponse:
    conversation = await conversation_queries.get_conversation(session, conversation_id)
    if conversation is None:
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

    async def events() -> AsyncIterator[dict[str, str]]:
        event_id = 0
        yield {
            "event": "conversation.updated",
            "id": str(event_id),
            "data": json.dumps(initial),
        }
        while True:
            await asyncio.sleep(15)
            event_id += 1
            yield {
                "event": "heartbeat",
                "id": str(event_id),
                "data": json.dumps({"timestamp": datetime.now(tz=UTC).isoformat()}),
            }

    return EventSourceResponse(events(), ping=15)
