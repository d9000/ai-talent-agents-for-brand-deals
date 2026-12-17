import json
import time
from collections.abc import AsyncIterator
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from app.agent.llm_gateway import ModelChunk, ModelGateway, ModelMessage, ModelRequest, ModelResult
from app.agent.providers.errors import ProviderError

RETRYABLE_STATUSES = {408, 409, 429, 500, 502, 503, 504, 529}


class DeepSeekGateway(ModelGateway):
    provider = "deepseek"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        timeout_seconds: float = 120,
        input_price: Decimal = Decimal("0.27"),
        cached_input_price: Decimal = Decimal("0.07"),
        output_price: Decimal = Decimal("1.10"),
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport
        self._input_price = input_price
        self._cached_input_price = cached_input_price
        self._output_price = output_price

    async def complete(self, request: ModelRequest) -> ModelResult:
        payload = _payload(request, model=self._model, stream=False)
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers=_headers(self._api_key),
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise ProviderError(
                self.provider,
                f"DeepSeek request failed: {type(exc).__name__}",
                retryable=True,
            ) from exc

        latency_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise ProviderError(
                self.provider,
                _error_message(response),
                status_code=response.status_code,
                retryable=response.status_code in RETRYABLE_STATUSES,
            )

        data = response.json()
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        if not isinstance(text, str):
            text = ""
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        cached_tokens = int(usage.get("prompt_cache_hit_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        details = usage.get("completion_tokens_details") or {}
        reasoning_tokens = int(details.get("reasoning_tokens") or 0)
        return ModelResult(
            text=text,
            tool_calls=(),
            provider=self.provider,
            model=self._model,
            effort=request.effort,
            prompt_tokens=prompt_tokens,
            cached_input_tokens=cached_tokens,
            completion_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            cost_usd=_cost(
                prompt_tokens=prompt_tokens,
                cached_tokens=cached_tokens,
                completion_tokens=completion_tokens,
                input_price=self._input_price,
                cached_input_price=self._cached_input_price,
                output_price=self._output_price,
            ),
            ttft_ms=latency_ms,
            latency_ms=latency_ms,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        payload = _payload(request, model=self._model, stream=True)
        started = time.perf_counter()
        ttft_ms = 0
        usage: dict[str, Any] = {}
        try:
            async with (
                httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client,
                client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    headers=_headers(self._api_key),
                    json=payload,
                ) as response,
            ):
                if response.status_code >= 400:
                    await response.aread()
                    raise ProviderError(
                        self.provider,
                        _error_message(response),
                        status_code=response.status_code,
                        retryable=response.status_code in RETRYABLE_STATUSES,
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        data = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    stream_error = _stream_error(data)
                    if stream_error is not None:
                        raise stream_error
                    if data.get("usage"):
                        usage = data["usage"]
                    choice = (data.get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}
                    text = delta.get("content")
                    if isinstance(text, str) and text:
                        if ttft_ms == 0:
                            ttft_ms = int((time.perf_counter() - started) * 1000)
                        yield ModelChunk(text=text, provider=self.provider, model=self._model)
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise ProviderError(
                self.provider,
                f"DeepSeek request failed: {type(exc).__name__}",
                retryable=True,
            ) from exc

        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        cached_tokens = int(usage.get("prompt_cache_hit_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        details = usage.get("completion_tokens_details") or {}
        reasoning_tokens = int(details.get("reasoning_tokens") or 0)
        yield ModelChunk(
            done=True,
            provider=self.provider,
            model=self._model,
            prompt_tokens=prompt_tokens,
            cached_input_tokens=cached_tokens,
            completion_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            cost_usd=_cost(
                prompt_tokens=prompt_tokens,
                cached_tokens=cached_tokens,
                completion_tokens=completion_tokens,
                input_price=self._input_price,
                cached_input_price=self._cached_input_price,
                output_price=self._output_price,
            ),
            ttft_ms=ttft_ms,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


def _payload(request: ModelRequest, *, model: str, stream: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [_message(message) for message in request.messages],
        "max_tokens": request.max_output_tokens,
        "stream": stream,
    }
    if stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def _message(message: ModelMessage) -> dict[str, str]:
    return {"role": message.role, "content": message.content}


def _headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _stream_error(data: dict[str, Any]) -> ProviderError | None:
    error = data.get("error")
    if not isinstance(error, dict):
        return None
    message = error.get("message")
    if not isinstance(message, str):
        message = "DeepSeek stream failed"
    code = str(error.get("code") or error.get("type") or "")
    if code in {"insufficient_quota", "insufficient_balance"}:
        status_code = 402
    elif "rate" in code.lower():
        status_code = 429
    else:
        status_code = 400
    return ProviderError(
        "deepseek",
        message,
        status_code=status_code,
        retryable=status_code in RETRYABLE_STATUSES,
    )


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"DeepSeek returned HTTP {response.status_code}"
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str):
            return message
    return f"DeepSeek returned HTTP {response.status_code}"


def _cost(
    *,
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
    input_price: Decimal,
    cached_input_price: Decimal,
    output_price: Decimal,
) -> Decimal:
    uncached = max(0, prompt_tokens - cached_tokens)
    total = (
        Decimal(uncached) * input_price
        + Decimal(cached_tokens) * cached_input_price
        + Decimal(completion_tokens) * output_price
    ) / Decimal("1000000")
    return total.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
