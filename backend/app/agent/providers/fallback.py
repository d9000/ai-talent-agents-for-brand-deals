import asyncio
import random
from collections.abc import AsyncIterator
from dataclasses import replace

import structlog

from app.agent.llm_gateway import ModelChunk, ModelGateway, ModelRequest, ModelResult
from app.agent.providers.circuit_breaker import CircuitBreaker, CircuitState
from app.agent.providers.errors import ProviderError
from app.lib.sentry import capture_llm_fallback

logger = structlog.get_logger(__name__)


class FallbackGateway(ModelGateway):
    def __init__(
        self,
        primary: ModelGateway,
        fallback: ModelGateway,
        *,
        primary_retries: int = 1,
        primary_ttft_timeout_seconds: float = 30,
        fallback_ttft_timeout_seconds: float = 60,
        fallback_effort: str | None = None,
        circuit_failures: int = 3,
        circuit_cooldown_seconds: int = 60,
        primary_breaker: CircuitBreaker | None = None,
        fallback_breaker: CircuitBreaker | None = None,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._primary_retries = max(0, primary_retries)
        self._primary_ttft_timeout = primary_ttft_timeout_seconds
        self._fallback_ttft_timeout = fallback_ttft_timeout_seconds
        self._fallback_effort = fallback_effort
        self._primary_breaker = primary_breaker or CircuitBreaker(
            failure_threshold=circuit_failures,
            cooldown_seconds=circuit_cooldown_seconds,
        )
        self._fallback_breaker = fallback_breaker or CircuitBreaker(
            failure_threshold=circuit_failures,
            cooldown_seconds=circuit_cooldown_seconds,
        )

    async def complete(self, request: ModelRequest) -> ModelResult:
        primary_error: ProviderError | None = None
        if self._primary_breaker.allow_request():
            for attempt in range(self._primary_retries + 1):
                try:
                    result = await self._primary.complete(request)
                    self._primary_breaker.record_success()
                    return result
                except ProviderError as exc:
                    primary_error = exc
                    logger.warning(
                        "llm_primary_failed",
                        attempt=attempt,
                        provider=exc.provider,
                        status_code=exc.status_code,
                        retryable=exc.retryable,
                        error_class=type(exc).__name__,
                    )
                    if not exc.should_fallback:
                        raise
                    self._primary_breaker.record_failure()
                    if self._primary_breaker.state is CircuitState.OPEN:
                        break
                    if exc.retryable and attempt < self._primary_retries:
                        await asyncio.sleep(random.uniform(0.25, 0.75))
                        continue
                    break
        else:
            primary_error = ProviderError(
                _provider_name(self._primary),
                "primary circuit open",
                retryable=False,
            )
            logger.warning("llm_primary_circuit_open", provider=primary_error.provider)

        if primary_error is None:
            raise RuntimeError("Primary gateway failed without an error")

        self._require_fallback_circuit()
        capture_llm_fallback(
            primary_provider=primary_error.provider,
            fallback_provider=_provider_name(self._fallback),
            error_class=type(primary_error).__name__,
        )
        fallback_request = self._fallback_request(request)
        try:
            result = await self._fallback.complete(fallback_request)
        except ProviderError:
            self._fallback_breaker.record_failure()
            logger.exception(
                "llm_fallback_failed",
                primary_provider=primary_error.provider,
                primary_status=primary_error.status_code,
            )
            raise
        self._fallback_breaker.record_success()
        return replace(
            result,
            fallback_used=True,
            fallback_reason=f"{primary_error.provider}: {primary_error}",
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        primary_error: ProviderError | None = None
        if self._primary_breaker.allow_request():
            for attempt in range(self._primary_retries + 1):
                emitted = False
                try:
                    async for chunk in _stream_with_ttft(
                        self._primary,
                        request,
                        self._primary_ttft_timeout,
                    ):
                        emitted = True
                        yield chunk
                    self._primary_breaker.record_success()
                    return
                except ProviderError as exc:
                    primary_error = exc
                    logger.warning(
                        "llm_primary_stream_failed",
                        attempt=attempt,
                        provider=exc.provider,
                        status_code=exc.status_code,
                        retryable=exc.retryable,
                        emitted=emitted,
                        error_class=type(exc).__name__,
                    )
                    if not exc.should_fallback:
                        raise
                    self._primary_breaker.record_failure()
                    if emitted:
                        yield ModelChunk(
                            reset=True,
                            provider=_provider_name(self._primary),
                        )
                        break
                    if self._primary_breaker.state is CircuitState.OPEN:
                        break
                    if exc.retryable and attempt < self._primary_retries:
                        await asyncio.sleep(random.uniform(0.25, 0.75))
                        continue
                    break
        else:
            primary_error = ProviderError(
                _provider_name(self._primary),
                "primary circuit open",
                retryable=False,
            )
            logger.warning("llm_primary_circuit_open", provider=primary_error.provider)

        if primary_error is None:
            raise RuntimeError("Primary gateway failed without an error")

        self._require_fallback_circuit()
        capture_llm_fallback(
            primary_provider=primary_error.provider,
            fallback_provider=_provider_name(self._fallback),
            error_class=type(primary_error).__name__,
        )
        fallback_request = self._fallback_request(request)
        try:
            async for chunk in _stream_with_ttft(
                self._fallback,
                fallback_request,
                self._fallback_ttft_timeout,
            ):
                if chunk.done:
                    yield replace(
                        chunk,
                        fallback_used=True,
                        fallback_reason=f"{primary_error.provider}: {primary_error}",
                    )
                else:
                    yield chunk
        except ProviderError:
            self._fallback_breaker.record_failure()
            logger.exception(
                "llm_fallback_stream_failed",
                primary_provider=primary_error.provider,
                primary_status=primary_error.status_code,
            )
            raise
        self._fallback_breaker.record_success()

    def _fallback_request(self, request: ModelRequest) -> ModelRequest:
        if self._fallback_effort is None:
            return request
        return replace(request, effort=self._fallback_effort)

    def _require_fallback_circuit(self) -> None:
        if not self._fallback_breaker.allow_request():
            raise ProviderError(
                _provider_name(self._fallback),
                "fallback circuit open",
                retryable=True,
            )


async def _stream_with_ttft(
    gateway: ModelGateway,
    request: ModelRequest,
    timeout_seconds: float,
) -> AsyncIterator[ModelChunk]:
    stream = gateway.stream(request)
    try:
        first = await asyncio.wait_for(stream.__anext__(), timeout=timeout_seconds)
    except StopAsyncIteration:
        return
    except TimeoutError as exc:
        close = getattr(stream, "aclose", None)
        if close is not None:
            await close()
        raise ProviderError(
            _provider_name(gateway),
            f"first token timeout after {timeout_seconds:g}s",
            retryable=True,
        ) from exc

    yield first
    async for chunk in stream:
        yield chunk


def _provider_name(gateway: ModelGateway) -> str:
    return getattr(gateway, "provider", "unknown")
