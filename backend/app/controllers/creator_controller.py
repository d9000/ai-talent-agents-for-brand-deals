from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.entities.auth import Principal
from app.entities.deal import CreatorRules, RateCardItem
from app.policies.access_policies import require_creator_scope
from app.queries import creator_queries
from app.schemas.creator import (
    ActiveDealRead,
    CreatorDetail,
    CreatorListResponse,
    CreatorSummary,
    RateCardItemRead,
    RateCardRead,
    RateCardUpdate,
    RulesRead,
    RulesUpdate,
    VoiceRead,
    VoiceUpdate,
)
from app.types.errors import AppError
from app.workflows import creator_workflows


async def list_creators(session: AsyncSession) -> CreatorListResponse:
    creators = await creator_queries.list_creators(session)
    return CreatorListResponse(items=[_summary(creator) for creator in creators])


async def get_creator(session: AsyncSession, creator_id: UUID) -> CreatorDetail:
    creator = await creator_queries.get_creator(session, creator_id)
    if creator is None:
        raise _not_found("Creator not found", "That creator is not available.")
    deals = await creator_queries.list_active_deals(session, creator.id)
    return CreatorDetail(
        **_summary(creator).model_dump(),
        timezone=creator.timezone,
        active_deals=[
            ActiveDealRead(
                brand_name=deal.brand_name,
                category=deal.category,
                exclusivity_scope=deal.exclusivity_scope,
                starts_at=deal.starts_at,
                ends_at=deal.ends_at,
                notes=deal.notes,
            )
            for deal in deals
        ],
    )


async def get_rate_card(
    session: AsyncSession,
    principal: Principal,
    creator_id: UUID,
) -> RateCardRead:
    require_creator_scope(principal, creator_id)
    rate_card = await creator_queries.get_current_rate_card(session, creator_id)
    if rate_card is None:
        raise _not_found("Rate card not found", "That creator has no current rate card.")
    items = await creator_queries.list_rate_card_items(session, rate_card.id)
    return RateCardRead(
        version=rate_card.version,
        effective_from=rate_card.effective_from,
        is_current=rate_card.is_current,
        items=[
            RateCardItemRead(
                kind=item.kind,
                list_price=item.list_price,
                floor_price=item.floor_price,
                unit=item.unit,
            )
            for item in items
        ],
    )


async def get_rules(
    session: AsyncSession,
    principal: Principal,
    creator_id: UUID,
) -> RulesRead:
    require_creator_scope(principal, creator_id)
    rate_card = await creator_queries.get_current_rate_card(session, creator_id)
    if rate_card is None:
        raise _not_found("Rules not found", "That creator has no current rules.")
    rules = await creator_queries.get_rules(session, rate_card.id)
    if rules is None:
        raise _not_found("Rules not found", "That creator has no current rules.")
    return RulesRead(
        usage_rate_pct=float(rules.usage_rate_pct),
        usage_max_days=rules.usage_max_days,
        exclusivity_rate_pct=float(rules.exclusivity_rate_pct),
        exclusivity_max_days=rules.exclusivity_max_days,
        bundle_min_items=rules.bundle_min_items,
        bundle_discount_pct=float(rules.bundle_discount_pct),
        payment_terms_max_days=rules.payment_terms_max_days,
        blocked_categories=rules.blocked_categories,
        approval_categories=rules.approval_categories,
        approval_formats=rules.approval_formats,
        notes=rules.notes,
    )


async def get_voice(
    session: AsyncSession,
    principal: Principal,
    creator_id: UUID,
) -> VoiceRead:
    require_creator_scope(principal, creator_id)
    voice = await creator_queries.get_voice(session, creator_id)
    if voice is None:
        raise _not_found("Voice not found", "That creator has no voice profile.")
    return _voice_read(voice)


async def update_voice(
    session: AsyncSession,
    principal: Principal,
    creator_id: UUID,
    payload: VoiceUpdate,
) -> VoiceRead:
    require_creator_scope(principal, creator_id)
    await creator_workflows.update_voice(
        session,
        creator_id,
        tone=payload.tone,
        style=payload.style,
        emoji_policy=payload.emoji_policy,
        examples=payload.examples,
    )
    voice = await creator_queries.get_voice(session, creator_id)
    if voice is None:
        raise _not_found("Voice not found", "That creator has no voice profile.")
    return _voice_read(voice)


def _summary(creator: Any) -> CreatorSummary:
    return CreatorSummary(
        id=creator.id,
        slug=creator.slug,
        display_name=creator.display_name,
        vertical=creator.vertical,
        languages=creator.languages,
        currency=creator.currency,
    )


def _voice_read(voice: Any) -> VoiceRead:
    return VoiceRead(
        tone=voice.tone,
        style=voice.style,
        emoji_policy=voice.emoji_policy,
        examples=voice.examples,
        updated_at=voice.updated_at,
    )


def _not_found(title: str, detail: str) -> AppError:
    return AppError(status_code=404, code="NOT_FOUND", title=title, detail=detail)


async def update_rate_card(
    session: AsyncSession,
    principal: Principal,
    creator_id: UUID,
    payload: RateCardUpdate,
) -> RateCardRead:
    require_creator_scope(principal, creator_id)
    items = tuple(
        RateCardItem(
            kind=item.kind,
            list_price=item.list_price,
            floor_price=item.floor_price,
            unit=item.unit,
        )
        for item in payload.items
    )
    await creator_workflows.update_rate_card(
        session,
        creator_id,
        items=items,
        rules=_rules_from(payload.rules),
    )
    return await get_rate_card(session, principal, creator_id)


async def update_rules(
    session: AsyncSession,
    principal: Principal,
    creator_id: UUID,
    payload: RulesUpdate,
) -> RulesRead:
    require_creator_scope(principal, creator_id)
    await creator_workflows.update_rules(
        session,
        creator_id,
        rules=_rules_from(payload),
    )
    return await get_rules(session, principal, creator_id)


def _rules_from(payload: RulesUpdate) -> CreatorRules:
    return CreatorRules(
        usage_rate_pct=payload.usage_rate_pct,
        usage_max_days=payload.usage_max_days,
        exclusivity_rate_pct=payload.exclusivity_rate_pct,
        exclusivity_max_days=payload.exclusivity_max_days,
        bundle_min_items=payload.bundle_min_items,
        bundle_discount_pct=payload.bundle_discount_pct,
        payment_terms_max_days=payload.payment_terms_max_days,
        blocked_categories=tuple(payload.blocked_categories),
        approval_categories=tuple(payload.approval_categories),
        approval_formats=tuple(payload.approval_formats),
        notes=payload.notes,
    )
