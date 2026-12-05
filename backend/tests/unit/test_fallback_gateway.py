from decimal import Decimal

import pytest

from app.agent.llm_gateway import ModelChunk, ModelRequest, ModelResult
from app.agent.providers.errors import ProviderError
from app.agent.providers.fallback import FallbackGateway


class FakeProvider:
    def __init__(self, *, error: ProviderError | None = None, text: str = "ok") -> None:
        self.error = error
        self.text = text

    async def complete(self, request: ModelRequest) -> ModelResult:
        if self.error is not None:
            raise self.error
        return ModelResult(
            text=self.text,
            tool_calls=(),
            provider="fake",
            model="fake",
            effort=request.effort,
            cost_usd=Decimal("0"),
        )

    async def stream(self, request: ModelRequest):
        result = await self.complete(request)
        yield ModelChunk(text=result.text)
        yield ModelChunk(done=True)


@pytest.mark.asyncio
async def test_fallback_gateway_uses_fallback_on_retryable_failure() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "rate limited", status_code=429, retryable=True)
        ),
        FakeProvider(text="fallback reply"),
        primary_retries=0,
    )

    result = await gateway.complete(ModelRequest(messages=[]))

    assert result.text == "fallback reply"
    assert result.fallback_used is True
    assert "rate limited" in (result.fallback_reason or "")


@pytest.mark.asyncio
async def test_fallback_gateway_returns_primary_success_without_fallback() -> None:
    gateway = FallbackGateway(
        FakeProvider(text="primary reply"),
        FakeProvider(text="fallback reply"),
        primary_retries=0,
    )

    result = await gateway.complete(ModelRequest(messages=[]))

    assert result.text == "primary reply"
    assert result.fallback_used is False


@pytest.mark.asyncio
async def test_fallback_gateway_retries_retryable_primary_error(monkeypatch) -> None:
    class SequenceProvider:
        def __init__(self) -> None:
            self.calls = 0

        async def complete(self, request: ModelRequest) -> ModelResult:
            self.calls += 1
            if self.calls == 1:
                raise ProviderError("primary", "temporary", status_code=503, retryable=True)
            return ModelResult(
                text="after retry",
                tool_calls=(),
                provider="fake",
                model="fake",
                effort=request.effort,
            )

        async def stream(self, request: ModelRequest):
            raise AssertionError("unused")

    async def no_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr("app.agent.providers.fallback.asyncio.sleep", no_sleep)
    primary = SequenceProvider()
    gateway = FallbackGateway(primary, FakeProvider(text="fallback"), primary_retries=1)

    result = await gateway.complete(ModelRequest(messages=[]))

    assert result.text == "after retry"
    assert primary.calls == 2


@pytest.mark.asyncio
async def test_fallback_gateway_propagates_fallback_failure() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "rate limited", status_code=429, retryable=True)
        ),
        FakeProvider(error=ProviderError("fallback", "also down", status_code=503, retryable=True)),
        primary_retries=0,
    )

    with pytest.raises(ProviderError, match="also down"):
        await gateway.complete(ModelRequest(messages=[]))


@pytest.mark.asyncio
async def test_fallback_gateway_stream_delegates_to_complete() -> None:
    gateway = FallbackGateway(FakeProvider(text="stream reply"), FakeProvider(), primary_retries=0)

    chunks = [chunk async for chunk in gateway.stream(ModelRequest(messages=[]))]

    assert chunks[0].text == "stream reply"
    assert chunks[-1].done is True


@pytest.mark.asyncio
async def test_fallback_gateway_does_not_fallback_on_invalid_request() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "bad request", status_code=400, retryable=False)
        ),
        FakeProvider(text="fallback reply"),
        primary_retries=0,
    )

    with pytest.raises(ProviderError, match="bad request"):
        await gateway.complete(ModelRequest(messages=[]))


@pytest.mark.asyncio
async def test_fallback_gateway_streams_fallback_before_first_token() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "rate limited", status_code=429, retryable=True)
        ),
        FakeProvider(text="fallback stream"),
        primary_retries=0,
    )

    chunks = [chunk async for chunk in gateway.stream(ModelRequest(messages=[]))]

    assert chunks[0].text == "fallback stream"
    assert chunks[-1].done is True
    assert chunks[-1].fallback_used is True
    assert "rate limited" in (chunks[-1].fallback_reason or "")


@pytest.mark.asyncio
async def test_fallback_gateway_resets_and_retries_after_partial_stream() -> None:
    class PartialProvider:
        async def complete(self, request: ModelRequest) -> ModelResult:
            raise AssertionError("complete should not be called")

        async def stream(self, request: ModelRequest):
            yield ModelChunk(text="partial")
            raise ProviderError("primary", "mid-stream failure", status_code=503, retryable=True)

    gateway = FallbackGateway(
        PartialProvider(),
        FakeProvider(text="fallback stream"),
        primary_retries=1,
    )

    chunks = [chunk async for chunk in gateway.stream(ModelRequest(messages=[]))]

    assert chunks[0].text == "partial"
    assert chunks[1].reset is True
    assert chunks[2].text == "fallback stream"
    assert chunks[-1].fallback_used is True
    assert "mid-stream failure" in (chunks[-1].fallback_reason or "")


@pytest.mark.asyncio
async def test_fallback_gateway_falls_back_on_auth_or_balance_error() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "insufficient balance", status_code=402, retryable=False)
        ),
        FakeProvider(text="fallback reply"),
        primary_retries=0,
    )

    result = await gateway.complete(ModelRequest(messages=[]))

    assert result.text == "fallback reply"
    assert result.fallback_used is True


@pytest.mark.asyncio
async def test_primary_circuit_opens_and_routes_to_fallback() -> None:
    class CountingProvider(FakeProvider):
        def __init__(self) -> None:
            super().__init__(
                error=ProviderError("primary", "rate limited", status_code=429, retryable=True)
            )
            self.calls = 0

        async def complete(self, request: ModelRequest) -> ModelResult:
            self.calls += 1
            return await super().complete(request)

    primary = CountingProvider()
    fallback = FakeProvider(text="fallback reply")
    gateway = FallbackGateway(
        primary,
        fallback,
        primary_retries=0,
        circuit_failures=2,
        circuit_cooldown_seconds=60,
    )

    for _ in range(2):
        await gateway.complete(ModelRequest(messages=[]))

    third = await gateway.complete(ModelRequest(messages=[]))

    assert primary.calls == 2
    assert third.text == "fallback reply"
    assert "circuit open" in (third.fallback_reason or "")


@pytest.mark.asyncio
async def test_primary_ttft_timeout_falls_back() -> None:
    class SlowProvider:
        async def complete(self, request: ModelRequest) -> ModelResult:
            raise AssertionError("complete should not be called")

        async def stream(self, request: ModelRequest):
            import asyncio

            await asyncio.sleep(0.2)
            yield ModelChunk(text="too late")
            yield ModelChunk(done=True)

    gateway = FallbackGateway(
        SlowProvider(),
        FakeProvider(text="fast fallback"),
        primary_retries=0,
        primary_ttft_timeout_seconds=0.01,
    )

    chunks = [chunk async for chunk in gateway.stream(ModelRequest(messages=[]))]

    assert chunks[0].text == "fast fallback"
    assert chunks[-1].fallback_used is True
    assert "first token timeout" in (chunks[-1].fallback_reason or "")


@pytest.mark.asyncio
async def test_fallback_circuit_opens_after_repeated_fallback_failures() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "rate limited", status_code=429, retryable=True)
        ),
        FakeProvider(error=ProviderError("fallback", "also down", status_code=503, retryable=True)),
        primary_retries=0,
        circuit_failures=1,
    )

    with pytest.raises(ProviderError, match="also down"):
        await gateway.complete(ModelRequest(messages=[]))

    with pytest.raises(ProviderError, match="fallback circuit open"):
        await gateway.complete(ModelRequest(messages=[]))


@pytest.mark.asyncio
async def test_fallback_uses_configured_effort() -> None:
    gateway = FallbackGateway(
        FakeProvider(
            error=ProviderError("primary", "rate limited", status_code=429, retryable=True)
        ),
        FakeProvider(text="fallback reply"),
        primary_retries=0,
        fallback_effort="xhigh",
    )

    result = await gateway.complete(ModelRequest(messages=[], effort="high"))

    assert result.effort == "xhigh"
