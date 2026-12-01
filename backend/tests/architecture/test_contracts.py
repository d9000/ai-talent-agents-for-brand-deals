from decimal import Decimal

import pytest

from app.agent.llm_gateway import ModelMessage, ModelRequest, StubModelGateway
from app.agent.runner import StubAgentRunner
from app.agent.state import AgentState
from app.lib.sse import InMemoryEventPublisher, encode_sse
from app.types.events import StreamEvent, StreamEventType


@pytest.mark.asyncio
async def test_stub_gateway_complete_returns_provider_metadata() -> None:
    gateway = StubModelGateway(text="hello", provider="test-provider", model="test-model")

    result = await gateway.complete(ModelRequest(messages=[]))

    assert result.text == "hello"
    assert result.provider == "test-provider"
    assert result.model == "test-model"
    assert result.effort == "high"
    assert result.cost_usd == Decimal("0")
    assert result.fallback_used is False


@pytest.mark.asyncio
async def test_stub_gateway_stream_yields_text_then_done() -> None:
    gateway = StubModelGateway(text="hello")

    chunks = [chunk async for chunk in gateway.stream(ModelRequest(messages=[]))]

    assert [chunk.text for chunk in chunks] == ["hello", None]
    assert [chunk.done for chunk in chunks] == [False, True]


@pytest.mark.asyncio
async def test_stub_agent_runner_propagates_gateway_metadata() -> None:
    runner = StubAgentRunner(
        StubModelGateway(text="draft", provider="test-provider", model="test-model")
    )
    state: AgentState = {
        "conversation_id": "conversation-1",
        "effort": "high",
        "messages": [ModelMessage(role="user", content="hello")],
    }

    result = await runner.run(state)

    assert result["draft"] == "draft"
    assert result["provider"] == "test-provider"
    assert result["model"] == "test-model"
    assert result["effort"] == "high"
    assert result["attempt"] == 1
    assert result["fallback_used"] is False

    resumed = await runner.resume(result)
    assert resumed["attempt"] == 2


def test_encode_sse_includes_id_type_and_json_data() -> None:
    event = StreamEvent(
        type=StreamEventType.MESSAGE_DELTA,
        data={"text": "hello"},
        event_id="event-1",
    )

    assert encode_sse(event) == ('id: event-1\nevent: message.delta\ndata: {"text":"hello"}\n\n')


def test_encode_sse_omits_id_when_absent() -> None:
    event = StreamEvent(
        type=StreamEventType.HEARTBEAT,
        data={"status": "ok"},
    )

    assert encode_sse(event) == 'event: heartbeat\ndata: {"status":"ok"}\n\n'


def test_in_memory_publisher_keeps_event_order() -> None:
    publisher = InMemoryEventPublisher()
    started = StreamEvent(type=StreamEventType.MESSAGE_STARTED)
    completed = StreamEvent(type=StreamEventType.MESSAGE_COMPLETED)

    publisher.publish(started)
    publisher.publish(completed)

    assert publisher.events == [started, completed]
