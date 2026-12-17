import asyncio
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.extraction import (
    apply_term_overrides,
    extract_instruction_terms,
    extract_terms,
)
from app.agent.graph import run_agent
from app.agent.intent_rules import is_safe_acceptance
from app.agent.llm_gateway import ModelGateway
from app.agent.providers.errors import ProviderError
from app.agent.providers.factory import build_gateway
from app.agent.state import AgentState
from app.commands import (
    agent_run_commands,
    agreement_commands,
    approval_commands,
    conversation_commands,
)
from app.config import Settings, get_settings
from app.db.session import session_factory
from app.entities.agent import ApprovalSnapshot
from app.entities.conversation import ConversationContext
from app.entities.creator import ActiveDealContext, CreatorContext, CreatorVoice
from app.entities.deal import (
    CreatorRules,
    DealTerms,
    DeliverableRequest,
    Quote,
    RateCard,
    RateCardItem,
)
from app.entities.enums import (
    ApprovalReasonCode,
    ApprovalStatus,
    ConversationStatus,
    DealSheetStatus,
    DeliverableKind,
    Intent,
    MessageAuthor,
    RateUnit,
)
from app.lib.event_bus import event_bus
from app.queries import conversation_queries, creator_queries
from app.rules.inbox_rules import score_inbox
from app.rules.terms_rules import canonical_terms, terms_hash

logger = structlog.get_logger(__name__)
_recovery_tasks: set[asyncio.Task[None]] = set()


class AgentTurnError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class PersistedTurn:
    status: str
    needs_attention: bool
    version: int | None = None
    total: Decimal | None = None
    approval_id: UUID | None = None
    message_id: UUID | None = None


async def run_agent_turn(
    conversation_id: UUID,
    run_id: UUID,
    *,
    gateway: ModelGateway | None = None,
    settings: Settings | None = None,
) -> None:
    settings = settings or get_settings()
    gateway = gateway or build_gateway(settings)

    async with session_factory() as session:
        run = await conversation_queries.get_agent_run(session, run_id)
        if run is None or run.status != "running":
            return

        try:
            if gateway is None:
                raise AgentTurnError(
                    "MODEL_UNAVAILABLE",
                    "No model provider is configured.",
                )

            conversation = await conversation_queries.get_conversation(
                session,
                conversation_id,
            )
            if conversation is None:
                raise AgentTurnError("NOT_FOUND", "Conversation not found.")
            inbound = await conversation_queries.get_message(session, run.inbound_message_id)
            if inbound is None:
                raise AgentTurnError("NOT_FOUND", "Inbound message not found.")
            brand = await conversation_queries.get_brand(session, conversation.brand_id)

            creator_context, rate_card = await _creator_context(session, conversation.creator_id)
            post_close_agreement = None
            if conversation.status == ConversationStatus.CLOSED.value:
                post_close_agreement = await conversation_queries.get_latest_agreement(
                    session, conversation.id
                )
            conversation_context = await _conversation_context(
                session,
                conversation.id,
                brand.name if brand is not None else "Brand",
                conversation.current_offer_total is not None,
            )
            quoted_total = await _current_quote_total(session, conversation.id)
            resume = await _resume_context(session, inbound)
            if resume is not None:
                approval_id, resume_decision, resume_text = resume
                approval_row = await conversation_queries.get_approval(session, approval_id)
                terms = (
                    _terms_from_payload(approval_row.proposed_terms)
                    if approval_row is not None
                    else None
                )
                if terms is None:
                    terms = await _terms_from_deal_sheet(session, conversation.id)
                if resume_decision == "instruct" and terms is not None:
                    instruction = resume_text or ""
                    changed_terms = await extract_instruction_terms(
                        gateway,
                        instruction,
                        tuple(item.kind.value for item in rate_card.items.values()),
                    )
                    if changed_terms is not None:
                        terms = _merge_instruction_terms(terms, changed_terms, instruction)
                    else:
                        terms = apply_term_overrides(terms, instruction)
                inbound_body = _resume_inbound_body(resume_decision)
            else:
                resume_decision = None
                if is_safe_acceptance(inbound.body, quoted_total):
                    terms = await _terms_from_deal_sheet(session, conversation.id)
                else:
                    terms = await extract_terms(
                        gateway,
                        inbound.body,
                        tuple(item.kind.value for item in rate_card.items.values()),
                    )
                if terms is None:
                    terms = await _terms_from_deal_sheet(session, conversation.id)
                if terms is not None and not is_safe_acceptance(inbound.body, quoted_total):
                    terms = apply_term_overrides(terms, inbound.body)
                    if post_close_agreement is not None:
                        base_terms = _terms_from_payload(post_close_agreement.terms)
                        if base_terms is not None:
                            terms = _merge_post_close_terms(base_terms, terms, inbound.body)
                inbound_body = inbound.body

            approval = await _approval_snapshot(session, conversation.id, terms)
            state: AgentState = {
                "conversation_id": conversation.id,
                "creator_id": conversation.creator_id,
                "brand_id": conversation.brand_id,
                "inbound_message_id": inbound.id,
                "inbound_body": inbound_body,
                "resume_decision": resume_decision,
                "creator_context": creator_context,
                "conversation_context": conversation_context,
                "deal_terms": terms,
                "quoted_total": quoted_total,
                "provider": run.provider,
                "model": run.model,
                "effort": run.effort,
                "attempt": 0,
            }
            if approval is not None:
                state["approval"] = approval

            stream_message_id = uuid4()
            stream_started = False

            def publish_reset() -> None:
                nonlocal stream_started
                stream_started = False
                event_bus.publish(
                    conversation.id,
                    {
                        "event": "message.reset",
                        "data": {"message_id": str(stream_message_id)},
                    },
                    store=False,
                )

            def publish_delta(delta: str) -> None:
                nonlocal stream_started
                if not stream_started:
                    stream_started = True
                    event_bus.publish(
                        conversation.id,
                        {
                            "event": "message.started",
                            "data": {
                                "message_id": str(stream_message_id),
                                "role": "agent",
                            },
                        },
                        store=False,
                    )
                event_bus.publish(
                    conversation.id,
                    {
                        "event": "message.delta",
                        "data": {
                            "message_id": str(stream_message_id),
                            "delta": delta,
                        },
                    },
                    store=False,
                )

            result = await run_agent(
                gateway,
                state,
                on_delta=publish_delta,
                on_reset=publish_reset,
            )
            if conversation.status == ConversationStatus.CLOSED.value and terms is not None:
                latest_agreement = await conversation_queries.get_latest_agreement(
                    session, conversation.id
                )
                if latest_agreement is not None:
                    result["close_decision"] = None
                    if latest_agreement.terms_hash != terms_hash(terms):
                        result["approval"] = ApprovalSnapshot(
                            reason_code=ApprovalReasonCode.POST_CLOSE_CHANGE,
                            terms=terms,
                            terms_hash=terms_hash(terms),
                            status=ApprovalStatus.PENDING,
                            recommendation=(
                                "The brand changed terms after close; "
                                "the creator must approve the amendment."
                            ),
                        )
            persisted = await _persist_result(
                session,
                run,
                conversation,
                inbound.body,
                result,
                stream_message_id=stream_message_id,
            )
            await session.commit()
            _publish_result(conversation.id, result, persisted)
        except AgentTurnError as exc:
            await session.rollback()
            await _fail(session, run_id, exc.code)
            event_bus.publish(
                conversation_id,
                {
                    "event": "error",
                    "data": {
                        "code": exc.code,
                        "title": "Agent unavailable",
                        "detail": str(exc),
                        "retryable": exc.code == "MODEL_UNAVAILABLE",
                    },
                },
            )
        except ProviderError as exc:
            await session.rollback()
            logger.warning(
                "agent_provider_unavailable",
                conversation_id=str(conversation_id),
                provider=exc.provider,
                status_code=exc.status_code,
                retryable=exc.retryable,
            )
            await _fail(session, run_id, "MODEL_UNAVAILABLE")
            event_bus.publish(
                conversation_id,
                {
                    "event": "error",
                    "data": {
                        "code": "MODEL_UNAVAILABLE",
                        "title": "Model unavailable",
                        "detail": str(exc),
                        "retryable": True,
                    },
                },
            )
        except Exception:
            await session.rollback()
            logger.exception("agent_turn_failed", conversation_id=str(conversation_id))
            await _fail(session, run_id, "AGENT_UNAVAILABLE")
            event_bus.publish(
                conversation_id,
                {
                    "event": "error",
                    "data": {
                        "code": "AGENT_UNAVAILABLE",
                        "title": "Agent unavailable",
                        "detail": "The agent could not finish this turn.",
                        "retryable": True,
                    },
                },
            )


async def recover_running_turns(
    *,
    gateway: ModelGateway | None = None,
    settings: Settings | None = None,
    wait: bool = False,
) -> list[UUID]:
    async with session_factory() as session:
        runs = await conversation_queries.list_running_agent_runs(session)
        targets = [(run.conversation_id, run.id) for run in runs]

    tasks: list[asyncio.Task[None]] = []
    for conversation_id, run_id in targets:
        task = asyncio.create_task(
            run_agent_turn(
                conversation_id,
                run_id,
                gateway=gateway,
                settings=settings,
            )
        )
        tasks.append(task)

    if wait:
        await asyncio.gather(*tasks)
    else:
        for task in tasks:
            _recovery_tasks.add(task)
            task.add_done_callback(_recovery_tasks.discard)
    return [run_id for _, run_id in targets]


async def _creator_context(
    session: AsyncSession,
    creator_id: UUID,
) -> tuple[CreatorContext, RateCard]:
    creator = await creator_queries.get_creator(session, creator_id)
    rate_card = await creator_queries.get_current_rate_card(session, creator_id)
    if creator is None or rate_card is None:
        raise AgentTurnError("NOT_FOUND", "Creator context is incomplete.")
    items = await creator_queries.list_rate_card_items(session, rate_card.id)
    rules = await creator_queries.get_rules(session, rate_card.id)
    voice = await creator_queries.get_voice(session, creator_id)
    active_deals = await creator_queries.list_active_deals(session, creator_id)
    if rules is None or voice is None:
        raise AgentTurnError("NOT_FOUND", "Creator rules or voice are missing.")

    rate_items = {
        DeliverableKind(item.kind): RateCardItem(
            kind=DeliverableKind(item.kind),
            list_price=item.list_price,
            floor_price=item.floor_price,
            unit=RateUnit(item.unit),
        )
        for item in items
    }
    card = RateCard(version=rate_card.version, items=rate_items)
    creator_rules = CreatorRules(
        usage_rate_pct=rules.usage_rate_pct,
        usage_max_days=rules.usage_max_days,
        exclusivity_rate_pct=rules.exclusivity_rate_pct,
        exclusivity_max_days=rules.exclusivity_max_days,
        bundle_min_items=rules.bundle_min_items,
        bundle_discount_pct=rules.bundle_discount_pct,
        payment_terms_max_days=rules.payment_terms_max_days,
        blocked_categories=tuple(rules.blocked_categories),
        approval_categories=tuple(rules.approval_categories),
        approval_formats=tuple(rules.approval_formats),
        notes=rules.notes,
    )
    creator_voice = CreatorVoice(
        tone=voice.tone,
        style=voice.style,
        emoji_policy=voice.emoji_policy,
        examples=tuple(voice.examples),
    )
    deals = tuple(
        ActiveDealContext(
            brand_name=deal.brand_name,
            category=deal.category,
            exclusivity_scope=deal.exclusivity_scope,
            ends_at=deal.ends_at,
        )
        for deal in active_deals
    )
    return (
        CreatorContext(
            creator_id=creator.id,
            display_name=creator.display_name,
            currency=creator.currency,
            rate_card=card,
            rules=creator_rules,
            voice=creator_voice,
            active_deals=deals,
        ),
        card,
    )


async def _resume_context(
    session: AsyncSession,
    inbound: Any,
) -> tuple[UUID, str, str | None] | None:
    marker = inbound.client_message_id or ""
    if not marker.startswith("approval-decision:"):
        return None
    try:
        approval_id = UUID(marker.removeprefix("approval-decision:"))
    except ValueError:
        return None
    decision = await conversation_queries.get_approval_decision(session, approval_id)
    if decision is None:
        return None
    return approval_id, decision.decision, decision.free_text


def _resume_inbound_body(decision: str) -> str:
    if decision == "approve":
        return "The creator approved the exact terms; we accept the deal."
    if decision == "reject":
        return (
            "The creator rejected this exception. Tell the brand clearly that these terms "
            "are not available; keep the existing quote and do not close."
        )
    return (
        "The creator approved a revised counter. Present the quoted terms to the brand "
        "in your own words; do not close until the brand confirms."
    )


async def _conversation_context(
    session: AsyncSession,
    conversation_id: UUID,
    brand_name: str,
    has_previous_offer: bool,
) -> ConversationContext:
    messages = await conversation_queries.list_messages(
        session,
        conversation_id,
        limit=20,
        offset=0,
    )
    recent = tuple(f"{message.author}: {message.body}" for message in messages[-10:])
    return ConversationContext(
        conversation_id=conversation_id,
        brand_name=brand_name,
        recent_messages=recent,
        has_previous_offer=has_previous_offer,
    )


async def _approval_snapshot(
    session: AsyncSession,
    conversation_id: UUID,
    terms: DealTerms | None,
) -> ApprovalSnapshot | None:
    if terms is None:
        return None
    row = await conversation_queries.get_latest_approval(session, conversation_id)
    if row is None:
        return None
    if row.terms_hash != terms_hash(terms):
        return None
    return ApprovalSnapshot(
        reason_code=ApprovalReasonCode(row.reason_code),
        terms=terms,
        terms_hash=row.terms_hash,
        status=ApprovalStatus(row.status),
        recommendation=row.agent_recommendation,
        approval_id=row.id,
    )


async def _persist_result(
    session: AsyncSession,
    run: Any,
    conversation: Any,
    inbound_body: str,
    result: AgentState,
    *,
    stream_message_id: UUID | None = None,
) -> PersistedTurn:
    quote = result.get("quote")
    terms = result.get("deal_terms")
    intent = result.get("intent")
    qualification = result.get("qualification")
    approval = result.get("approval")
    decision = result.get("close_decision")
    draft = result.get("draft")

    if qualification is not None and qualification.is_spam:
        status = ConversationStatus.FILTERED
    elif intent is Intent.DECLINE or (
        qualification is not None and qualification.blocked_category is not None
    ):
        status = ConversationStatus.DECLINED
    elif decision is not None and decision.allowed:
        status = ConversationStatus.CLOSED
    elif approval is not None and result.get("resume_decision") not in {"reject", "instruct"}:
        status = ConversationStatus.AWAITING_CREATOR
    elif quote is None:
        status = ConversationStatus.QUALIFYING
    else:
        status = ConversationStatus.NEGOTIATING

    needs_attention = status is ConversationStatus.AWAITING_CREATOR
    filtered_reason = (
        "spam"
        if status is ConversationStatus.FILTERED
        else qualification.blocked_category
        if qualification is not None and qualification.blocked_category is not None
        else None
    )

    deal_sheet = await conversation_queries.get_deal_sheet(session, conversation.id)
    version_number: int | None = None
    version_total: Decimal | None = None
    if quote is not None and terms is not None and deal_sheet is not None:
        version_number = deal_sheet.current_version + 1
        version_total = quote.total
        await conversation_commands.create_quoted_version(
            session,
            deal_sheet_id=deal_sheet.id,
            version=version_number,
            terms=_terms_payload(terms, quote),
            quote=quote,
            currency=conversation.currency,
        )
        await conversation_commands.update_deal_sheet(
            session,
            deal_sheet,
            current_version=version_number,
            status=DealSheetStatus.CLOSED
            if status is ConversationStatus.CLOSED
            else DealSheetStatus.QUOTED,
        )

    approval_id: UUID | None = None
    if approval is not None and terms is not None and approval.status == ApprovalStatus.PENDING:
        pending = await conversation_queries.get_pending_approval(session, conversation.id)
        if pending is None:
            created = await approval_commands.create_approval(
                session,
                conversation_id=conversation.id,
                reason_code=approval.reason_code,
                proposed_terms=_terms_payload(terms, quote)
                if quote is not None
                else canonical_terms(terms),
                terms_hash=terms_hash(terms),
                agent_recommendation=approval.recommendation,
            )
            approval_id = created.id
        else:
            approval_id = pending.id

    if decision is not None and decision.allowed and quote is not None and terms is not None:
        first_offer = (
            conversation.first_offer_total
            or (terms.offer_total if terms is not None else None)
            or _first_offer(inbound_body)
            or quote.total
        )
        existing_version = await conversation_queries.get_max_agreement_version(
            session,
            conversation.id,
        )
        agreement = await agreement_commands.create_agreement(
            session,
            conversation_id=conversation.id,
            version=existing_version + 1,
            terms=_terms_payload(terms, quote),
            terms_hash=terms_hash(terms),
            total=quote.total,
            currency=conversation.currency,
            first_offer_total=first_offer,
            uplift_ratio=(quote.total / first_offer).quantize(
                Decimal("0.0001"),
                rounding=ROUND_HALF_UP,
            ),
        )
        await agreement_commands.supersede_previous_agreements(
            session,
            conversation_id=conversation.id,
            keep_version=agreement.version,
        )
        if deal_sheet is not None:
            await conversation_commands.update_deal_sheet(
                session,
                deal_sheet,
                current_version=deal_sheet.current_version,
                status=DealSheetStatus.CLOSED,
            )

    now = datetime.now(tz=UTC)
    await conversation_commands.update_conversation(
        session,
        conversation,
        status=status,
        current_offer_total=quote.total if quote is not None else None,
        first_offer_total=terms.offer_total if terms is not None else _first_offer(inbound_body),
        needs_attention=needs_attention,
        filtered_reason=filtered_reason,
        last_message_at=now,
        priority_score=score_inbox(qualification, terms),
    )

    message_id: UUID | None = None
    if draft:
        message = await conversation_commands.create_message(
            session,
            conversation_id=conversation.id,
            author=MessageAuthor.AGENT,
            body=draft,
            provider=result.get("provider"),
            model=result.get("model"),
            fallback_used=result.get("fallback_used", False),
            message_id=stream_message_id,
        )
        message_id = message.id

    await agent_run_commands.complete_run(
        session,
        run,
        provider=result.get("provider") or run.provider,
        model=result.get("model") or run.model,
        effort=result.get("effort") or run.effort,
        fallback_used=result.get("fallback_used", False),
        fallback_reason=result.get("fallback_reason"),
        prompt_tokens=result.get("prompt_tokens", 0),
        cached_input_tokens=result.get("cached_input_tokens", 0),
        completion_tokens=result.get("completion_tokens", 0),
        reasoning_tokens=result.get("reasoning_tokens", 0),
        cost_usd=result.get("cost_usd", Decimal("0")),
        ttft_ms=result.get("ttft_ms", 0),
        latency_ms=result.get("latency_ms", 0),
    )

    return PersistedTurn(
        status=status.value,
        needs_attention=needs_attention,
        version=version_number,
        total=version_total,
        approval_id=approval_id,
        message_id=message_id,
    )


def _publish_result(
    conversation_id: UUID,
    result: AgentState,
    persisted: PersistedTurn,
) -> None:
    event_bus.publish(
        conversation_id,
        {
            "event": "conversation.updated",
            "data": {
                "status": persisted.status,
                "needs_attention": persisted.needs_attention,
            },
        },
    )

    if persisted.version is not None:
        event_bus.publish(
            conversation_id,
            {
                "event": "deal_sheet.updated",
                "data": {
                    "conversation_id": str(conversation_id),
                    "version": persisted.version,
                    "total": str(persisted.total) if persisted.total is not None else None,
                },
            },
        )

    draft = result.get("draft")
    if draft:
        event_bus.publish(
            conversation_id,
            {
                "event": "message.completed",
                "data": {
                    "message_id": str(persisted.message_id) if persisted.message_id else None,
                    "body": draft,
                    "provider": result.get("provider"),
                    "model": result.get("model"),
                    "fallback_used": result.get("fallback_used", False),
                },
            },
        )

    approval = result.get("approval")
    if approval is not None and persisted.approval_id is not None:
        event_bus.publish(
            conversation_id,
            {
                "event": "approval.requested",
                "data": {
                    "approval_id": str(persisted.approval_id),
                    "reason_code": approval.reason_code.value,
                    "terms_hash": approval.terms_hash,
                },
            },
        )


async def _fail(session: AsyncSession, run_id: UUID, code: str) -> None:
    run = await conversation_queries.get_agent_run(session, run_id)
    if run is None:
        return
    await agent_run_commands.fail_run(session, run, error_code=code)
    await session.commit()


def _terms_payload(terms: DealTerms, quote: Quote | None) -> dict[str, Any]:
    payload = canonical_terms(terms)
    if quote is not None:
        payload.update(
            {
                "subtotal": str(quote.subtotal),
                "discount": str(quote.discount),
                "usage_fee": str(quote.usage_fee),
                "exclusivity_fee": str(quote.exclusivity_fee),
                "total": str(quote.total),
            }
        )
    return payload


async def _current_quote_total(session: AsyncSession, conversation_id: UUID) -> Decimal | None:
    deal_sheet = await conversation_queries.get_deal_sheet(session, conversation_id)
    if deal_sheet is None:
        return None
    version = await conversation_queries.get_deal_sheet_version(
        session, deal_sheet.id, deal_sheet.current_version
    )
    if version is None or not version.terms:
        return None
    raw_total = version.terms.get("total")
    if raw_total is None:
        return None
    try:
        return Decimal(str(raw_total))
    except ArithmeticError:
        return None


async def _terms_from_deal_sheet(session: AsyncSession, conversation_id: UUID) -> DealTerms | None:
    deal_sheet = await conversation_queries.get_deal_sheet(session, conversation_id)
    if deal_sheet is None:
        return None
    version = await conversation_queries.get_deal_sheet_version(
        session, deal_sheet.id, deal_sheet.current_version
    )
    if version is None or not version.terms:
        return None
    return _terms_from_payload(version.terms)


def _terms_from_payload(payload: dict[str, Any]) -> DealTerms | None:
    deliverables: list[DeliverableRequest] = []
    raw_items = payload.get("deliverables")
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            kind = item.get("kind")
            if not isinstance(kind, str):
                continue
            try:
                kind_enum = DeliverableKind(kind)
                quantity = int(item.get("quantity") or 1)
                raw_price = item.get("unit_price")
                unit_price = Decimal(str(raw_price)) if raw_price is not None else None
            except (ValueError, ArithmeticError):
                continue
            deliverables.append(
                DeliverableRequest(
                    kind=kind_enum,
                    quantity=quantity,
                    unit_price=unit_price,
                )
            )
    if not deliverables:
        return None
    return DealTerms(
        deliverables=tuple(deliverables),
        usage_days=int(payload.get("usage_days") or 0),
        exclusivity_days=int(payload.get("exclusivity_days") or 0),
        payment_terms_days=int(payload.get("payment_terms_days") or 30),
        categories=tuple(payload.get("categories") or ()),
        formats=tuple(payload.get("formats") or ()),
        launch_within_days=payload.get("launch_within_days"),
        usage_unlimited=bool(payload.get("usage_unlimited")),
        talking_points=tuple(payload.get("talking_points") or ()),
    )


def _merge_instruction_terms(
    base: DealTerms,
    changed: DealTerms,
    instruction: str,
) -> DealTerms:
    deliverables = list(base.deliverables)
    for item in changed.deliverables:
        existing = next((entry for entry in deliverables if entry.kind is item.kind), None)
        if existing is None:
            deliverables.append(item)
        else:
            deliverables[deliverables.index(existing)] = item
    overridden = apply_term_overrides(base, instruction)
    return replace(
        overridden,
        deliverables=tuple(deliverables),
        categories=changed.categories or base.categories,
        formats=tuple(dict.fromkeys((*base.formats, *changed.formats))),
        offer_total=changed.offer_total or base.offer_total,
        usage_unlimited=overridden.usage_unlimited or changed.usage_unlimited,
        talking_points=tuple(dict.fromkeys((*base.talking_points, *changed.talking_points))),
    )


def _merge_post_close_terms(
    base: DealTerms,
    changed: DealTerms,
    body: str,
) -> DealTerms:
    normalized = body.lower()
    additive = any(
        word in normalized for word in ("add", "also", "include", "plus", "another", "as well")
    )
    deliverables = list(base.deliverables)
    if additive:
        by_kind = {item.kind: item for item in deliverables}
        for item in changed.deliverables:
            existing = by_kind.get(item.kind)
            if existing is None:
                deliverables.append(item)
            else:
                index = deliverables.index(existing)
                add_another = "another" in normalized or "extra" in normalized
                deliverables[index] = DeliverableRequest(
                    kind=item.kind,
                    quantity=(existing.quantity + item.quantity if add_another else item.quantity),
                    unit_price=(
                        item.unit_price if item.unit_price is not None else existing.unit_price
                    ),
                )
    else:
        deliverables = list(changed.deliverables)

    overridden = apply_term_overrides(base, body)
    return replace(
        overridden,
        deliverables=tuple(deliverables),
        categories=changed.categories or base.categories,
        formats=tuple(dict.fromkeys((*base.formats, *changed.formats))),
        offer_total=changed.offer_total or base.offer_total,
        usage_unlimited=overridden.usage_unlimited or changed.usage_unlimited,
        talking_points=tuple(dict.fromkeys((*base.talking_points, *changed.talking_points))),
    )


def _first_offer(body: str) -> Decimal | None:
    match = re.search(r"\$\s*([\d,]+(?:\.\d{1,2})?)", body)
    if match is None:
        return None
    try:
        return Decimal(match.group(1).replace(",", ""))
    except ArithmeticError:
        return None
