import json
from decimal import Decimal

import httpx
import pytest

from app.agent.llm_gateway import ModelMessage, ModelRequest
from app.agent.providers.deepseek import DeepSeekGateway
from app.agent.providers.errors import ProviderError


def _request() -> ModelRequest:
    return ModelRequest(messages=[ModelMessage(role="user", content="hi")])


def _gateway(handler) -> DeepSeekGateway:
    return DeepSeekGateway(
        api_key="test-key",
        model="deepseek-chat",
        base_url="https://api.deepseek.test",
        transport=httpx.MockTransport(handler),
    )


def _sse(events: list[dict]) -> str:
    return "\n\n".join(f"data: {json.dumps(event)}" for event in events) + "\n\n"


@pytest.mark.asyncio
async def test_deepseek_complete_parses_text_usage_and_cost() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "deepseek-chat"
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "hello from deepseek"}}],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 4,
                    "prompt_cache_hit_tokens": 2,
                    "completion_tokens_details": {"reasoning_tokens": 1},
                },
            },
        )

    result = await _gateway(handler).complete(_request())

    assert result.text == "hello from deepseek"
    assert result.provider == "deepseek"
    assert result.model == "deepseek-chat"
    assert result.prompt_tokens == 10
    assert result.cached_input_tokens == 2
    assert result.completion_tokens == 4
    assert result.reasoning_tokens == 1
    assert result.cost_usd == Decimal("0.000007")


@pytest.mark.asyncio
async def test_deepseek_stream_yields_deltas_and_usage() -> None:
    events = [
        {"choices": [{"delta": {"content": "streamed "}}]},
        {"choices": [{"delta": {"content": "reply"}}]},
        {
            "choices": [],
            "usage": {
                "prompt_tokens": 9,
                "completion_tokens": 2,
                "prompt_cache_hit_tokens": 0,
            },
        },
    ]
    gateway = _gateway(
        lambda request: httpx.Response(
            200,
            content=_sse(events),
            headers={"content-type": "text/event-stream"},
        )
    )

    chunks = [chunk async for chunk in gateway.stream(_request())]

    assert [chunk.text for chunk in chunks if chunk.text] == ["streamed ", "reply"]
    assert chunks[-1].done is True
    assert chunks[-1].prompt_tokens == 9
    assert chunks[-1].completion_tokens == 2


@pytest.mark.asyncio
async def test_deepseek_http_and_transport_errors_are_provider_errors() -> None:
    with pytest.raises(ProviderError) as bad_request:
        await _gateway(
            lambda request: httpx.Response(400, json={"error": {"message": "bad request"}})
        ).complete(_request())
    assert bad_request.value.status_code == 400
    assert bad_request.value.retryable is False

    with pytest.raises(ProviderError) as server_error:
        await _gateway(lambda request: httpx.Response(503, text="down")).complete(_request())
    assert server_error.value.status_code == 503
    assert server_error.value.retryable is True

    def network_failure(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with pytest.raises(ProviderError) as network:
        await _gateway(network_failure).complete(_request())
    assert network.value.retryable is True


@pytest.mark.asyncio
async def test_deepseek_stream_error_event_raises_fallbackable_error() -> None:
    event = {
        "error": {
            "message": "You have insufficient balance.",
            "type": "insufficient_balance",
            "code": "insufficient_balance",
        }
    }
    gateway = _gateway(
        lambda request: httpx.Response(
            200,
            content=_sse([event]),
            headers={"content-type": "text/event-stream"},
        )
    )

    with pytest.raises(ProviderError) as caught:
        [chunk async for chunk in gateway.stream(_request())]

    assert caught.value.status_code == 402
    assert caught.value.should_fallback is True
