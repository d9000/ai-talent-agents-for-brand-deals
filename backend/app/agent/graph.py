from collections.abc import Callable
from typing import Any, cast

from langgraph.graph import END, START, StateGraph

from app.agent.llm_gateway import ModelGateway
from app.agent.nodes.core import (
    ask_info,
    classify,
    close,
    decline,
    escalate,
    filter_message,
    gather,
    guard,
    make_draft_node,
    persist,
    plan,
    qualify,
    route_after_guard,
    route_after_qualify,
)
from app.agent.state import AgentState


def build_agent_graph(
    gateway: ModelGateway,
    on_delta: Callable[[str], None] | None = None,
    on_reset: Callable[[], None] | None = None,
) -> Any:
    builder: Any = StateGraph(AgentState)

    builder.add_node("classify", classify)
    builder.add_node("qualify", qualify)
    builder.add_node("ask_info", ask_info)
    builder.add_node("decline", decline)
    builder.add_node("filter", filter_message)
    builder.add_node("plan", plan)
    builder.add_node("gather", gather)
    builder.add_node("draft", make_draft_node(gateway, on_delta, on_reset))
    builder.add_node("guard", guard)
    builder.add_node("escalate", escalate)
    builder.add_node("close", close)
    builder.add_node("persist", persist)

    builder.add_edge(START, "classify")
    builder.add_edge("classify", "qualify")
    builder.add_conditional_edges(
        "qualify",
        route_after_qualify,
        {
            "decline": "decline",
            "filter": "filter",
            "ask_info": "ask_info",
            "plan": "plan",
        },
    )
    builder.add_edge("plan", "gather")
    builder.add_edge("gather", "draft")
    builder.add_edge("draft", "guard")
    builder.add_conditional_edges(
        "guard",
        route_after_guard,
        {
            "escalate": "escalate",
            "close": "close",
            "persist": "persist",
        },
    )

    for terminal in ("ask_info", "decline", "filter", "escalate", "close", "persist"):
        builder.add_edge(terminal, END)

    return builder.compile()


async def run_agent(
    gateway: ModelGateway,
    state: AgentState,
    on_delta: Callable[[str], None] | None = None,
    on_reset: Callable[[], None] | None = None,
) -> AgentState:
    graph = build_agent_graph(gateway, on_delta, on_reset)
    result = await graph.ainvoke(state)
    return cast(AgentState, result)
