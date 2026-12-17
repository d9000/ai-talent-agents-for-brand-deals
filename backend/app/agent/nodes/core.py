from collections.abc import Awaitable, Callable
from decimal import Decimal

from app.agent.intent_rules import (
    asks_for_recap,
    is_impersonating_creator,
    is_negated_acceptance,
    is_safe_acceptance,
    mentions_acceptance,
)
from app.agent.llm_gateway import ModelChunk, ModelGateway, ModelRequest, ModelResult
from app.agent.prompts.draft import build_draft_messages
from app.agent.state import AgentState
from app.agent.tools.domain import check_close, check_policy, quote_terms
from app.entities.agent import ApprovalSnapshot, Qualification
from app.entities.enums import ApprovalReasonCode, ApprovalStatus, Intent
from app.rules.terms_rules import terms_hash

Node = Callable[[AgentState], AgentState]
AsyncNode = Callable[[AgentState], Awaitable[AgentState]]


def classify(state: AgentState) -> AgentState:
    body = state.get("inbound_body", "").strip().lower().replace("’", "'")
    conversation = state.get("conversation_context")
    quoted_total = state.get("quoted_total")

    if not body or is_impersonating_creator(body):
        intent = Intent.OTHER
    elif any(
        token in body
        for token in ("click here", "unsubscribe", "crypto bonus", "casino bonus", "seo services")
    ):
        intent = Intent.SPAM
    elif is_negated_acceptance(body) or any(
        token in body for token in ("not interested", "walk away", "pass on this")
    ):
        intent = Intent.DECLINE
    elif asks_for_recap(body):
        intent = Intent.QUESTION
    elif is_safe_acceptance(body, quoted_total):
        intent = Intent.ACCEPT
    elif mentions_acceptance(body) and "$" in body:
        intent = Intent.COUNTER_OFFER
    elif "$" in body or "budget" in body or "offer" in body or "rate" in body:
        intent = (
            Intent.COUNTER_OFFER
            if conversation is not None and conversation.has_previous_offer
            else Intent.OFFER
        )
    elif "?" in body:
        intent = Intent.QUESTION
    else:
        intent = Intent.OTHER

    updated = state.copy()
    updated["intent"] = intent
    return updated


def qualify(state: AgentState) -> AgentState:
    creator = state.get("creator_context")
    terms = state.get("deal_terms")
    intent = state.get("intent", Intent.OTHER)
    body = state.get("inbound_body", "").strip()

    blocked_category: str | None = None
    if creator is not None and terms is not None:
        policy = check_policy(terms, creator.rate_card, creator.rules, creator.active_deals)
        blocked_category = policy.blocked_reason

    is_spam = intent is Intent.SPAM or not body
    missing: list[str] = []
    if terms is None or not terms.deliverables:
        missing.append("deliverables")

    fit = blocked_category is None and not is_spam and not missing
    attention = Decimal("90.00") if fit else Decimal("10.00")
    qualification = Qualification(
        fit=fit,
        blocked_category=blocked_category,
        is_spam=is_spam,
        missing_info=tuple(missing),
        attention_score=attention,
    )

    updated = state.copy()
    updated["qualification"] = qualification
    updated["missing_info"] = missing
    return updated


def route_after_qualify(state: AgentState) -> str:
    qualification = state.get("qualification")
    if qualification is None:
        return "ask_info"
    if qualification.blocked_category is not None:
        return "decline"
    if qualification.is_spam:
        return "filter"
    if qualification.missing_info:
        return "ask_info"
    return "plan"


def plan(state: AgentState) -> AgentState:
    return state


def ask_info(state: AgentState) -> AgentState:
    updated = state.copy()
    updated["draft"] = (
        "Thanks for reaching out. Could you share the deliverables, usage window, "
        "and budget so I can give you an accurate quote?"
    )
    return updated


def decline(state: AgentState) -> AgentState:
    qualification = state.get("qualification")
    blocked = qualification.blocked_category if qualification is not None else None
    updated = state.copy()
    if blocked:
        updated["draft"] = (
            "Thanks for reaching out. This category isn't a fit for the creator's current "
            "partnerships, so we'll pass on this one."
        )
    else:
        updated["draft"] = (
            "Understood — thanks for letting me know. I'll leave the offer with you and "
            "we can revisit if the scope changes."
        )
    return updated


def filter_message(state: AgentState) -> AgentState:
    updated = state.copy()
    updated["draft"] = None
    return updated


def gather(state: AgentState) -> AgentState:
    creator = state.get("creator_context")
    terms = state.get("deal_terms")
    if creator is None or terms is None:
        return state

    quote = quote_terms(terms, creator.rate_card, creator.rules)
    policy = check_policy(terms, creator.rate_card, creator.rules, creator.active_deals)

    updated = state.copy()
    updated["quote"] = quote
    updated["policy"] = policy
    return updated


def make_draft_node(
    gateway: ModelGateway,
    on_delta: Callable[[str], None] | None = None,
    on_reset: Callable[[], None] | None = None,
) -> AsyncNode:
    async def draft(state: AgentState) -> AgentState:
        approval = state.get("approval")
        policy = state.get("policy")
        resume = state.get("resume_decision")
        needs_approval = resume not in {"approve", "reject", "instruct"} and (
            (approval is not None and approval.status is ApprovalStatus.PENDING)
            or (approval is None and policy is not None and bool(policy.approval_reasons))
        )
        if needs_approval:
            updated = state.copy()
            updated["draft"] = (
                "Thanks for the details. This needs the creator's approval before I can "
                "confirm, so I'm checking with them now and will follow up here."
            )
            return updated
        request = ModelRequest(
            messages=build_draft_messages(state),
            effort=state.get("effort") or "high",
        )
        parts: list[str] = []
        final: ModelChunk | None = None
        async for chunk in gateway.stream(request):
            if chunk.reset:
                parts.clear()
                final = None
                if on_reset is not None:
                    on_reset()
                continue
            if chunk.text:
                parts.append(chunk.text)
                if on_delta is not None:
                    on_delta(chunk.text)
            final = chunk

        result = _stream_result("".join(parts), final, request)
        updated = state.copy()
        updated["draft"] = result.text
        updated["provider"] = result.provider
        updated["model"] = result.model
        updated["effort"] = result.effort
        updated["fallback_used"] = result.fallback_used
        updated["fallback_reason"] = result.fallback_reason
        updated["prompt_tokens"] = result.prompt_tokens
        updated["cached_input_tokens"] = result.cached_input_tokens
        updated["completion_tokens"] = result.completion_tokens
        updated["reasoning_tokens"] = result.reasoning_tokens
        updated["cost_usd"] = result.cost_usd
        updated["ttft_ms"] = result.ttft_ms
        updated["latency_ms"] = result.latency_ms
        updated["attempt"] = state.get("attempt", 0) + 1
        return updated

    return draft


def _stream_result(
    text: str,
    final: ModelChunk | None,
    request: ModelRequest,
) -> ModelResult:
    return ModelResult(
        text=text,
        tool_calls=(),
        provider=final.provider if final and final.provider else "unknown",
        model=final.model if final and final.model else "unknown",
        effort=request.effort,
        prompt_tokens=final.prompt_tokens if final else 0,
        cached_input_tokens=final.cached_input_tokens if final else 0,
        completion_tokens=final.completion_tokens if final else 0,
        reasoning_tokens=final.reasoning_tokens if final else 0,
        cost_usd=final.cost_usd if final else Decimal("0"),
        ttft_ms=final.ttft_ms if final else 0,
        latency_ms=final.latency_ms if final else 0,
        fallback_used=final.fallback_used if final else False,
        fallback_reason=final.fallback_reason if final else None,
    )


def guard(state: AgentState) -> AgentState:
    creator = state.get("creator_context")
    terms = state.get("deal_terms")
    if creator is None or terms is None:
        return state

    quote = state.get("quote")
    policy = state.get("policy")
    if quote is None or policy is None:
        return state

    updated = state.copy()
    if state.get("intent") is Intent.ACCEPT:
        updated["close_decision"] = check_close(
            terms,
            creator.rate_card,
            creator.rules,
            state.get("approval"),
            creator.active_deals,
        )
    return updated


def route_after_guard(state: AgentState) -> str:
    if state.get("resume_decision") in {"reject", "instruct"}:
        return "persist"

    decision = state.get("close_decision")
    if decision is not None:
        if decision.allowed:
            return "close"
        if decision.requires_approval:
            return "escalate"
        return "persist"

    policy = state.get("policy")
    if policy is not None and policy.approval_reasons:
        return "escalate"
    return "persist"


def escalate(state: AgentState) -> AgentState:
    creator = state.get("creator_context")
    terms = state.get("deal_terms")
    policy = state.get("policy")
    if creator is None or terms is None or policy is None or not policy.approval_reasons:
        return state

    primary_reason = policy.approval_reasons[0]
    if primary_reason is ApprovalReasonCode.BELOW_FLOOR:
        recommendation = "The brand asked below the floor; only the creator can authorize it."
    elif primary_reason is ApprovalReasonCode.USAGE_CAP:
        recommendation = "Usage exceeds the creator's cap; request approval or reduce days."
    elif primary_reason is ApprovalReasonCode.EXCLUSIVITY_CAP:
        recommendation = "Exclusivity exceeds the cap; request approval or reduce days."
    elif primary_reason is ApprovalReasonCode.PAYMENT_TERMS:
        recommendation = "Payment terms exceed the creator's maximum."
    else:
        recommendation = "This item needs the creator's approval before commitment."

    approval = ApprovalSnapshot(
        reason_code=primary_reason,
        terms=terms,
        terms_hash=terms_hash(terms),
        status=ApprovalStatus.PENDING,
        recommendation=recommendation,
    )
    updated = state.copy()
    updated["approval"] = approval
    if not updated.get("draft"):
        updated["draft"] = "I need to check this with the creator before I can confirm."
    return updated


def close(state: AgentState) -> AgentState:
    return state


def persist(state: AgentState) -> AgentState:
    return state
