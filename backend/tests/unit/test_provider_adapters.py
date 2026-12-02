import httpx
import pytest

from app.agent.llm_gateway import ModelMessage, ModelRequest
from app.agent.providers.gemini import GeminiGateway
from app.agent.providers.openai import OpenAIGateway


@pytest.mark.asyncio
async def test_openai_adapter_parses_text_and_usage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/responses")
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "hello from openai"}],
                    }
                ],
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 4,
                    "input_tokens_details": {"cached_tokens": 2},
                    "output_tokens_details": {"reasoning_tokens": 1},
                },
            },
        )

    gateway = OpenAIGateway(
        api_key="test-key",
        model="gpt-test",
        base_url="https://openai.test/v1",
        transport=httpx.MockTransport(handler),
    )
    result = await gateway.complete(
        ModelRequest(messages=[ModelMessage(role="user", content="hi")])
    )

    assert result.text == "hello from openai"
    assert result.provider == "openai"
    assert result.prompt_tokens == 10
    assert result.cached_input_tokens == 2
    assert result.completion_tokens == 4
    assert result.reasoning_tokens == 1


@pytest.mark.asyncio
async def test_gemini_adapter_parses_text_and_usage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith(":generateContent")
        assert request.headers["x-goog-api-key"] == "test-key"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "hello from gemini"}],
                        }
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 5,
                    "thoughtsTokenCount": 2,
                },
            },
        )

    gateway = GeminiGateway(
        api_key="test-key",
        model="gemini-test",
        base_url="https://gemini.test/v1beta",
        transport=httpx.MockTransport(handler),
    )
    result = await gateway.complete(
        ModelRequest(messages=[ModelMessage(role="user", content="hi")])
    )

    assert result.text == "hello from gemini"
    assert result.provider == "google"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 5
    assert result.reasoning_tokens == 2
