import json
from decimal import Decimal

import httpx
import pytest

from app.agent.llm_gateway import ModelMessage, ModelRequest
from app.agent.providers.errors import ProviderError
from app.agent.providers.gemini import GeminiGateway
from app.agent.providers.openai import OpenAIGateway


def _request() -> ModelRequest:
    return ModelRequest(messages=[ModelMessage(role="user", content="hi")])


def _openai(handler) -> OpenAIGateway:
    return OpenAIGateway(
        api_key="key",
        model="model",
        base_url="https://openai.test/v1",
        transport=httpx.MockTransport(handler),
    )


def _gemini(handler) -> GeminiGateway:
    return GeminiGateway(
        api_key="key",
        model="model",
        base_url="https://gemini.test/v1beta",
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.asyncio
async def test_openai_parses_nested_output_and_costs_tokens() -> None:
    gateway = _openai(
        lambda request: httpx.Response(
            200,
            json={
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "text", "text": "nested"}],
                    }
                ],
                "usage": {
                    "input_tokens": 8,
                    "output_tokens": 4,
                    "input_tokens_details": {"cached_tokens": 2},
                },
            },
        )
    )

    result = await gateway.complete(_request())

    assert result.text == "nested"
    assert result.cost_usd == Decimal("0.000052")


@pytest.mark.asyncio
async def test_openai_http_and_transport_errors_are_provider_errors() -> None:
    with pytest.raises(ProviderError) as bad_request:
        await _openai(
            lambda request: httpx.Response(400, json={"error": {"message": "bad key"}})
        ).complete(_request())
    assert bad_request.value.status_code == 400
    assert bad_request.value.retryable is False
    assert str(bad_request.value) == "bad key"

    with pytest.raises(ProviderError) as server_error:
        await _openai(lambda request: httpx.Response(500, text="oops")).complete(_request())
    assert server_error.value.status_code == 500
    assert server_error.value.retryable is True
    assert "HTTP 500" in str(server_error.value)

    def network_failure(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with pytest.raises(ProviderError) as network:
        await _openai(network_failure).complete(_request())
    assert network.value.retryable is True
    assert "ConnectError" in str(network.value)


@pytest.mark.asyncio
async def test_openai_stream_yields_deltas_and_usage() -> None:
    events = [
        {"type": "response.output_text.delta", "delta": "streamed "},
        {"type": "response.output_text.delta", "delta": "reply"},
        {
            "type": "response.completed",
            "response": {
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 4,
                    "input_tokens_details": {"cached_tokens": 2},
                }
            },
        },
    ]
    gateway = _openai(
        lambda request: httpx.Response(
            200,
            content="\n\n".join(f"data: {json.dumps(event)}" for event in events) + "\n\n",
            headers={"content-type": "text/event-stream"},
        )
    )

    chunks = [chunk async for chunk in gateway.stream(_request())]

    assert [chunk.text for chunk in chunks if chunk.text] == ["streamed ", "reply"]
    assert chunks[-1].done is True
    assert chunks[-1].prompt_tokens == 10
    assert chunks[-1].completion_tokens == 4
    assert chunks[-1].cost_usd == Decimal("0.000056")


@pytest.mark.asyncio
async def test_gemini_parses_usage_and_costs_tokens() -> None:
    gateway = _gemini(
        lambda request: httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "gemini"}]}}],
                "usageMetadata": {
                    "promptTokenCount": 10,
                    "candidatesTokenCount": 2,
                    "thoughtsTokenCount": 2,
                },
            },
        )
    )

    result = await gateway.complete(_request())

    assert result.text == "gemini"
    assert result.completion_tokens == 2
    assert result.reasoning_tokens == 2
    assert result.cost_usd == Decimal("0.000060")


@pytest.mark.asyncio
async def test_gemini_http_and_transport_errors_are_provider_errors() -> None:
    with pytest.raises(ProviderError) as bad_request:
        await _gemini(
            lambda request: httpx.Response(400, json={"error": {"message": "bad request"}})
        ).complete(_request())
    assert bad_request.value.status_code == 400
    assert bad_request.value.retryable is False

    def network_failure(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ProviderError) as timeout:
        await _gemini(network_failure).complete(_request())
    assert timeout.value.retryable is True
    assert "ReadTimeout" in str(timeout.value)


@pytest.mark.asyncio
async def test_gemini_stream_yields_deltas_and_usage() -> None:
    events = [
        {"candidates": [{"content": {"parts": [{"text": "gemini "}]}}]},
        {
            "candidates": [{"content": {"parts": [{"text": "stream"}]}}],
            "usageMetadata": {
                "promptTokenCount": 10,
                "candidatesTokenCount": 2,
                "thoughtsTokenCount": 2,
            },
        },
    ]
    gateway = _gemini(
        lambda request: httpx.Response(
            200,
            content="\n\n".join(f"data: {json.dumps(event)}" for event in events) + "\n\n",
            headers={"content-type": "text/event-stream"},
        )
    )

    chunks = [chunk async for chunk in gateway.stream(_request())]

    assert [chunk.text for chunk in chunks if chunk.text] == ["gemini ", "stream"]
    assert chunks[-1].done is True
    assert chunks[-1].prompt_tokens == 10
    assert chunks[-1].completion_tokens == 4
    assert chunks[-1].cost_usd == Decimal("0.000060")


@pytest.mark.asyncio
async def test_openai_stream_error_event_raises_fallbackable_error() -> None:
    events = [
        {"type": "response.created"},
        {
            "type": "error",
            "error": {
                "message": "You have no credits remaining.",
                "type": "insufficient_quota",
                "code": "credit_balance_exhausted",
            },
        },
    ]
    gateway = _openai(
        lambda request: httpx.Response(
            200,
            content="\n\n".join(f"data: {json.dumps(event)}" for event in events) + "\n\n",
            headers={"content-type": "text/event-stream"},
        )
    )

    with pytest.raises(ProviderError) as caught:
        [chunk async for chunk in gateway.stream(_request())]

    assert caught.value.status_code == 402
    assert caught.value.should_fallback is True
    assert "no credits" in str(caught.value)
