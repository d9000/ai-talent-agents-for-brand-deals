from typing import Protocol

from app.agent.graph import run_agent
from app.agent.llm_gateway import ModelGateway, ModelRequest
from app.agent.state import AgentState


class AgentRunner(Protocol):
    async def run(self, state: AgentState) -> AgentState: ...

    async def resume(self, state: AgentState) -> AgentState: ...


class StubAgentRunner:
    def __init__(self, gateway: ModelGateway) -> None:
        self._gateway = gateway

    async def run(self, state: AgentState) -> AgentState:
        request = ModelRequest(
            messages=state.get("messages", []),
            effort=state.get("effort") or "high",
        )
        result = await self._gateway.complete(request)

        updated: AgentState = state.copy()
        updated["draft"] = result.text
        updated["provider"] = result.provider
        updated["model"] = result.model
        updated["effort"] = result.effort
        updated["fallback_used"] = result.fallback_used
        updated["fallback_reason"] = result.fallback_reason
        updated["attempt"] = state.get("attempt", 0) + 1
        return updated

    async def resume(self, state: AgentState) -> AgentState:
        return await self.run(state)


class GraphAgentRunner:
    def __init__(self, gateway: ModelGateway) -> None:
        self._gateway = gateway

    async def run(self, state: AgentState) -> AgentState:
        return await run_agent(self._gateway, state)

    async def resume(self, state: AgentState) -> AgentState:
        return await self.run(state)
