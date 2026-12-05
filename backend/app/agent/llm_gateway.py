from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

MessageRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ModelMessage:
    role: MessageRole
    content: str


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ModelRequest:
    messages: Sequence[ModelMessage]
    tools: Sequence[ToolSpec] = ()
    effort: str = "high"
    max_output_tokens: int = 8192
    stream: bool = False


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ModelChunk:
    text: str | None = None
    tool_call: ToolCall | None = None
    done: bool = False
    reset: bool = False
    provider: str | None = None
    model: str | None = None
    prompt_tokens: int = 0
    cached_input_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: Decimal = Decimal("0")
    ttft_ms: int = 0
    latency_ms: int = 0
    fallback_used: bool = False
    fallback_reason: str | None = None


@dataclass(frozen=True, slots=True)
class ModelResult:
    text: str
    tool_calls: Sequence[ToolCall]
    provider: str
    model: str
    effort: str
    prompt_tokens: int = 0
    cached_input_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: Decimal = Decimal("0")
    ttft_ms: int = 0
    latency_ms: int = 0
    fallback_used: bool = False
    fallback_reason: str | None = None


class ModelGateway(Protocol):
    async def complete(self, request: ModelRequest) -> ModelResult: ...

    def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]: ...


class StubModelGateway:
    def __init__(
        self,
        text: str = "stub response",
        provider: str = "stub",
        model: str = "stub",
    ) -> None:
        self._text = text
        self._provider = provider
        self._model = model

    async def complete(self, request: ModelRequest) -> ModelResult:
        return ModelResult(
            text=self._text,
            tool_calls=(),
            provider=self._provider,
            model=self._model,
            effort=request.effort,
        )

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        yield ModelChunk(text=self._text, provider=self._provider, model=self._model)
        yield ModelChunk(done=True, provider=self._provider, model=self._model)
