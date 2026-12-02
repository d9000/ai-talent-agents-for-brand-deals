import time
from collections.abc import AsyncIterator
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from app.agent.llm_gateway import ModelChunk, ModelGateway, ModelRequest, ModelResult
from app.agent.providers.errors import ProviderError

RETRYABLE_STATUSES = {408, 409, 429, 500, 502, 503, 504, 529}


class GeminiGateway(ModelGateway):
    provider = "google"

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
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": conversation}],
                }
            ],
            "generationConfig": {"maxOutputTokens": request.max_output_tokens},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self._base_url}/models/{self._model}:generateContent",
                    headers={
                        "x-goog-api-key": self._api_key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise ProviderError(
                self.provider,
                f"Gemini request failed: {type(exc).__name__}",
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
        usage = data.get("usageMetadata") or {}

        return ModelResult(
            text=text,
            tool_calls=(),
            provider=self.provider,
            model=self._model,
            effort=request.effort,
            prompt_tokens=int(usage.get("promptTokenCount") or 0),
            cached_input_tokens=int(usage.get("cachedContentTokenCount") or 0),
            completion_tokens=int(usage.get("candidatesTokenCount") or 0),
            reasoning_tokens=int(usage.get("thoughtsTokenCount") or 0),
            cost_usd=_cost(
                prompt_tokens=int(usage.get("promptTokenCount") or 0),
                cached_tokens=int(usage.get("cachedContentTokenCount") or 0),
                completion_tokens=int(usage.get("candidatesTokenCount") or 0)
                + int(usage.get("thoughtsTokenCount") or 0),
                input_price=self._input_price,
                cached_input_price=self._cached_input_price,
                output_price=self._output_price,
            ),
            ttft_ms=latency_ms,
            latency_ms=latency_ms,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        result = await self.complete(request)
        yield ModelChunk(text=result.text)
        yield ModelChunk(done=True)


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
    parts: list[str] = []
    for candidate in data.get("candidates") or []:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
    return "".join(parts)


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"Gemini returned HTTP {response.status_code}"
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str):
            return message
    return f"Gemini returned HTTP {response.status_code}"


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
