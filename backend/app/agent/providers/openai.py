import json
import time
from collections.abc import AsyncIterator
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from app.agent.llm_gateway import ModelChunk, ModelGateway, ModelRequest, ModelResult
from app.agent.providers.errors import ProviderError

RETRYABLE_STATUSES = {408, 409, 429, 500, 502, 503, 504, 529}


class OpenAIGateway(ModelGateway):
    provider = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        timeout_seconds: float = 120,
        input_price: Decimal = Decimal("2.00"),
        cached_input_price: Decimal = Decimal("0.10"),
        output_price: Decimal = Decimal("10.00"),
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
        system, conversation = _split_messages(request)
        payload: dict[str, Any] = {
            "model": self._model,
            "input": conversation,
            "max_output_tokens": request.max_output_tokens,
        }
        if system:
            payload["instructions"] = system
        if request.effort:
            payload["reasoning"] = {"effort": request.effort}

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self._base_url}/responses",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise ProviderError(
                self.provider,
                f"OpenAI request failed: {type(exc).__name__}",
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
        text = _output_text(data)
        usage = data.get("usage") or {}
        input_details = usage.get("input_tokens_details") or {}
        output_details = usage.get("output_tokens_details") or {}

        return ModelResult(
            text=text,
            tool_calls=(),
            provider=self.provider,
            model=self._model,
            effort=request.effort,
            prompt_tokens=int(usage.get("input_tokens") or 0),
            cached_input_tokens=int(input_details.get("cached_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
            reasoning_tokens=int(output_details.get("reasoning_tokens") or 0),
            cost_usd=_cost(
                prompt_tokens=int(usage.get("input_tokens") or 0),
                cached_tokens=int(input_details.get("cached_tokens") or 0),
                completion_tokens=int(usage.get("output_tokens") or 0),
                input_price=self._input_price,
                cached_input_price=self._cached_input_price,
                output_price=self._output_price,
            ),
            ttft_ms=latency_ms,
            latency_ms=latency_ms,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        system, conversation = _split_messages(request)
        payload: dict[str, Any] = {
            "model": self._model,
            "input": conversation,
            "max_output_tokens": request.max_output_tokens,
            "stream": True,
        }
        if system:
            payload["instructions"] = system
        if request.effort:
            payload["reasoning"] = {"effort": request.effort}

        started = time.perf_counter()
        ttft_ms = 0
        emitted_text = False
        completed = False
        try:
            async with (
                httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client,
                client.stream(
                    "POST",
                    f"{self._base_url}/responses",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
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
                    event_type = data.get("type")
                    if event_type in {
                        "response.output_text.delta",
                        "response.content_part.delta",
                    }:
                        delta = data.get("delta")
                        if isinstance(delta, str) and delta:
                            if ttft_ms == 0:
                                ttft_ms = int((time.perf_counter() - started) * 1000)
                            emitted_text = True
                            yield ModelChunk(
                                text=delta,
                                provider=self.provider,
                                model=self._model,
                            )
                    elif event_type == "response.completed":
                        response_payload = data.get("response") or {}
                        if not emitted_text:
                            text = _output_text(response_payload)
                            if text:
                                if ttft_ms == 0:
                                    ttft_ms = int((time.perf_counter() - started) * 1000)
                                emitted_text = True
                                yield ModelChunk(
                                    text=text,
                                    provider=self.provider,
                                    model=self._model,
                                )
                        usage = response_payload.get("usage") or {}
                        input_details = usage.get("input_tokens_details") or {}
                        output_details = usage.get("output_tokens_details") or {}
                        prompt_tokens = int(usage.get("input_tokens") or 0)
                        cached_tokens = int(input_details.get("cached_tokens") or 0)
                        completion_tokens = int(usage.get("output_tokens") or 0)
                        reasoning_tokens = int(output_details.get("reasoning_tokens") or 0)
                        latency_ms = int((time.perf_counter() - started) * 1000)
                        completed = True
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
                            latency_ms=latency_ms,
                        )
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise ProviderError(
                self.provider,
                f"OpenAI request failed: {type(exc).__name__}",
                retryable=True,
            ) from exc

        if not completed:
            yield ModelChunk(
                done=True,
                provider=self.provider,
                model=self._model,
                ttft_ms=ttft_ms,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )


def _split_messages(request: ModelRequest) -> tuple[str, str]:
    system = "\n\n".join(
        message.content for message in request.messages if message.role == "system"
    )
    conversation = "\n\n".join(
        f"{message.role.upper()}: {message.content}"
        for message in request.messages
        if message.role != "system"
    )
    return system, conversation


def _output_text(data: dict[str, Any]) -> str:
    text = data.get("output_text")
    if isinstance(text, str) and text:
        return text

    parts: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if isinstance(content, dict) and content.get("type") in {"output_text", "text"}:
                value = content.get("text")
                if isinstance(value, str):
                    parts.append(value)
    return "".join(parts)


def _stream_error(data: dict[str, Any]) -> ProviderError | None:
    error = data.get("error")
    if not isinstance(error, dict):
        response = data.get("response")
        error = response.get("error") if isinstance(response, dict) else None
    if not isinstance(error, dict):
        return None

    message = error.get("message")
    if not isinstance(message, str):
        message = "OpenAI stream failed"
    code = str(error.get("code") or error.get("type") or "")
    if code in {"insufficient_quota", "credit_balance_exhausted"}:
        status_code = 402
    elif "rate" in code.lower():
        status_code = 429
    else:
        status_code = 400
    return ProviderError(
        "openai",
        message,
        status_code=status_code,
        retryable=status_code in RETRYABLE_STATUSES,
    )


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"OpenAI returned HTTP {response.status_code}"
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str):
            return message
    return f"OpenAI returned HTTP {response.status_code}"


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
