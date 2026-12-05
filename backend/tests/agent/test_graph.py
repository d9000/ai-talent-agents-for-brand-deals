from decimal import Decimal
from uuid import UUID

import pytest

from app.agent.graph import run_agent
from app.agent.llm_gateway import ModelChunk, ModelRequest, StubModelGateway
from app.agent.state import AgentState
from app.entities.agent import ApprovalSnapshot
from app.entities.deal import DealTerms, DeliverableRequest
from app.entities.enums import (
    ApprovalReasonCode,
    ApprovalStatus,
    DeliverableKind,
    Intent,
)
from app.rules.terms_rules import terms_hash

STATE_IDS = {
    "conversation_id": UUID("22222222-2222-2222-2222-222222222222"),
    "creator_id": UUID("11111111-1111-1111-1111-111111111111"),
    "brand_id": UUID("33333333-3333-3333-3333-333333333333"),
    "inbound_message_id": UUID("44444444-4444-4444-4444-444444444444"),
}


def _state(
    creator_context,
    conversation_context,
    deal_terms: DealTerms | None,
    body: str,
    **extra: object,
) -> AgentState:
    return AgentState(
        **STATE_IDS,
        inbound_body=body,
        creator_context=creator_context,
        conversation_context=conversation_context,
        deal_terms=deal_terms,
        **extra,
    )


@pytest.mark.asyncio
async def test_graph_quotes_an_offer(creator_context, conversation_context, deal_terms) -> None:
    state = _state(
        creator_context,
        conversation_context,
        deal_terms,
        "We can offer $800 for a Reel and Stories.",
    )

    result = await run_agent(StubModelGateway(text="Here is the quote."), state)

    assert result["intent"] is Intent.OFFER
    assert result["draft"] == "Here is the quote."
    assert result["provider"] == "stub"
    assert result["quote"] is not None
    assert result["quote"].total == Decimal("2145.00")
    assert result.get("close_decision") is None


@pytest.mark.asyncio
async def test_graph_declines_blocked_category(creator_context, conversation_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        categories=("betting",),
    )
    state = _state(
        creator_context,
        conversation_context,
        terms,
        "We want to promote our new betting app.",
    )

    result = await run_agent(StubModelGateway(text="unused"), state)

    assert result["qualification"].blocked_category == "blocked category: betting"
    assert result["draft"] is not None
    assert "isn't a fit" in result["draft"]
    assert result.get("approval") is None


@pytest.mark.asyncio
async def test_graph_filters_spam(creator_context, conversation_context) -> None:
    state = _state(
        creator_context,
        conversation_context,
        None,
        "click here for a crypto bonus",
    )

    result = await run_agent(StubModelGateway(text="unused"), state)

    assert result["qualification"].is_spam is True
    assert result["draft"] is None


@pytest.mark.asyncio
async def test_graph_asks_for_missing_deliverables(creator_context, conversation_context) -> None:
    state = _state(
        creator_context,
        conversation_context,
        None,
        "Hi, we'd love to work together.",
    )

    result = await run_agent(StubModelGateway(text="unused"), state)

    assert "deliverables" in result["missing_info"]
    assert result["draft"] is not None
    assert "Could you share the deliverables" in result["draft"]


@pytest.mark.asyncio
async def test_graph_escalates_below_floor_offer(creator_context, conversation_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1, Decimal("900.00")),),
        usage_days=30,
        payment_terms_days=30,
    )
    state = _state(
        creator_context,
        conversation_context,
        terms,
        "We can offer $900 for a reel.",
    )

    result = await run_agent(StubModelGateway(text="I need to check."), state)

    assert result["approval"] is not None
    assert result["approval"].reason_code is ApprovalReasonCode.BELOW_FLOOR
    assert result["approval"].status is ApprovalStatus.PENDING


@pytest.mark.asyncio
async def test_graph_closes_accept_within_rules(
    creator_context, conversation_context, deal_terms
) -> None:
    state = _state(
        creator_context,
        conversation_context,
        deal_terms,
        "We accept the deal.",
    )

    result = await run_agent(StubModelGateway(text="Confirmed."), state)

    assert result["intent"] is Intent.ACCEPT
    assert result["close_decision"] is not None
    assert result["close_decision"].allowed is True


@pytest.mark.asyncio
async def test_graph_closes_accepted_terms_with_matching_approval(
    creator_context, conversation_context
) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1, Decimal("900.00")),),
        usage_days=30,
        payment_terms_days=30,
    )
    approval = ApprovalSnapshot(
        reason_code=ApprovalReasonCode.BELOW_FLOOR,
        terms=terms,
        terms_hash=terms_hash(terms),
        status=ApprovalStatus.APPROVED,
        recommendation="Approved.",
    )
    state = _state(
        creator_context,
        conversation_context,
        terms,
        "We accept the deal.",
        approval=approval,
    )

    result = await run_agent(StubModelGateway(text="Confirmed."), state)

    assert result["close_decision"] is not None
    assert result["close_decision"].allowed is True
    assert result["close_decision"].requires_approval is True


@pytest.mark.asyncio
async def test_graph_resets_partial_draft_and_keeps_retry_text(
    creator_context, conversation_context, deal_terms
) -> None:
    class ResettingGateway:
        async def complete(self, request: ModelRequest):
            raise AssertionError("unused")

        async def stream(self, request: ModelRequest):
            yield ModelChunk(text="partial ")
            yield ModelChunk(reset=True)
            yield ModelChunk(text="retried reply")
            yield ModelChunk(done=True, provider="stub", model="stub")

    resets = 0

    def on_reset() -> None:
        nonlocal resets
        resets += 1

    state = _state(
        creator_context,
        conversation_context,
        deal_terms,
        "We can offer $800 for a Reel and Stories.",
    )

    result = await run_agent(ResettingGateway(), state, on_reset=on_reset)

    assert result["draft"] == "retried reply"
    assert resets == 1
