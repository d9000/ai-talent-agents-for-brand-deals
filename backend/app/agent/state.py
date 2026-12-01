from typing import Any, TypedDict

from app.agent.llm_gateway import ModelMessage


class AgentState(TypedDict, total=False):
    conversation_id: str
    creator_id: str
    messages: list[ModelMessage]
    draft: str | None
    tool_results: list[dict[str, Any]]
    provider: str | None
    model: str | None
    effort: str | None
    fallback_used: bool
    fallback_reason: str | None
    error: str | None
    attempt: int
