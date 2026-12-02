import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.config import Settings
from app.controllers import event_controller
from app.db.models import Conversation
from app.db.session import session_factory
from app.entities.auth import Principal
from app.lib.event_bus import event_bus
from app.main import create_app
from app.types.errors import AppError

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run database-backed API tests.",
)

BRAND = Principal(
    session_id=uuid4(),
    username="demo",
    acting_role="brand",
    acting_creator_id=None,
    csrf_token="csrf",
)


@pytest.mark.asyncio
async def test_event_stream_replays_initial_and_history_events() -> None:
    async with session_factory() as session:
        conversation = (await session.scalars(select(Conversation).limit(1))).first()
        assert conversation is not None
        event_bus.publish(
            conversation.id,
            {"event": "message.completed", "data": {"body": "hello"}},
        )
        response = await event_controller.stream(conversation.id, BRAND, session)
        iterator = response.body_iterator
        first = await asyncio.wait_for(anext(iterator), timeout=2)
        second = await asyncio.wait_for(anext(iterator), timeout=2)
        await iterator.aclose()

    assert first["event"] == "conversation.updated"
    assert second["event"] == "message.completed"
    assert '"body": "hello"' in second["data"]


@pytest.mark.asyncio
async def test_event_stream_rejects_unknown_conversation() -> None:
    async with session_factory() as session:
        with pytest.raises(AppError) as caught:
            await event_controller.stream(uuid4(), BRAND, session)

    assert getattr(caught.value, "code", None) == "NOT_FOUND"


@pytest.mark.asyncio
async def test_app_lifespan_starts_and_stops() -> None:
    app = create_app(Settings(app_env="test", app_version="test-version"))

    async with app.router.lifespan_context(app):
        pass
