import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace

import structlog

from app.agent.llm_gateway import ModelChunk, ModelGateway, ModelRequest, ModelResult
from app.agent.providers.errors import ProviderError

logger = structlog.get_logger(__name__)


class FallbackGateway(ModelGateway):
    def __init__(
        self,
        primary: ModelGateway,
        fallback: ModelGateway,
        *,
        primary_retries: int = 1,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._primary_retries = primary_retries

    async def complete(self, request: ModelRequest) -> ModelResult:
        primary_error: ProviderError | None = None
        for attempt in range(self._primary_retries + 1):
            try:
                return await self._primary.complete(request)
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
                if not exc.retryable:
                    raise
                if attempt < self._primary_retries:
                    await asyncio.sleep(0.25 + 0.5 * attempt)

        if primary_error is None:
            raise RuntimeError("Primary gateway failed without an error")

        try:
            result = await self._fallback.complete(request)
        except ProviderError:
            logger.exception(
                "llm_fallback_failed",
                primary_provider=primary_error.provider,
                primary_status=primary_error.status_code,
            )
            raise

        return replace(
            result,
            fallback_used=True,
            fallback_reason=f"{primary_error.provider}: {primary_error}",
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        primary_error: ProviderError | None = None
        emitted = False
        for attempt in range(self._primary_retries + 1):
            try:
                async for chunk in self._primary.stream(request):
                    emitted = True
                    yield chunk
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
                if emitted or not exc.retryable:
                    raise
                if attempt < self._primary_retries:
                    await asyncio.sleep(0.25 + 0.5 * attempt)

        if primary_error is None:
            raise RuntimeError("Primary gateway failed without an error")

        try:
            async for chunk in self._fallback.stream(request):
                if chunk.done:
                    yield replace(
                        chunk,
                        fallback_used=True,
                        fallback_reason=f"{primary_error.provider}: {primary_error}",
                    )
                else:
                    yield chunk
        except ProviderError:
            logger.exception(
                "llm_fallback_stream_failed",
                primary_provider=primary_error.provider,
                primary_status=primary_error.status_code,
            )
            raise
