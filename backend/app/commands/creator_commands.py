from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CreatorRule, CreatorVoice, RateCard
from app.db.models import RateCardItem as RateCardItemModel
from app.entities.deal import CreatorRules, RateCardItem


async def update_voice(
    session: AsyncSession,
    voice: CreatorVoice,
    *,
    tone: str | None,
    style: str | None,
    emoji_policy: str | None,
    examples: list[str] | None,
) -> None:
    if tone is not None:
        voice.tone = tone
    if style is not None:
        voice.style = style
    if emoji_policy is not None:
        voice.emoji_policy = emoji_policy
    if examples is not None:
        voice.examples = examples
    await session.flush()


async def create_rate_card_version(
    session: AsyncSession,
    *,
    creator_id: UUID,
    version: int,
    items: Sequence[RateCardItem],
    rules: CreatorRules,
) -> RateCard:
    await session.execute(
        update(RateCard)
        .where(
            RateCard.creator_id == creator_id,
            RateCard.is_current.is_(True),
        )
        .values(is_current=False)
    )
    await session.flush()

    card = RateCard(creator_id=creator_id, version=version, is_current=True)
    session.add(card)
    await session.flush()

    for item in items:
        session.add(
            RateCardItemModel(
                rate_card_id=card.id,
                kind=item.kind.value,
                list_price=item.list_price,
                floor_price=item.floor_price,
                unit=item.unit.value,
            )
        )
    session.add(
        CreatorRule(
            rate_card_id=card.id,
            usage_rate_pct=rules.usage_rate_pct,
            usage_max_days=rules.usage_max_days,
            exclusivity_rate_pct=rules.exclusivity_rate_pct,
            exclusivity_max_days=rules.exclusivity_max_days,
            bundle_min_items=rules.bundle_min_items,
            bundle_discount_pct=rules.bundle_discount_pct,
            payment_terms_max_days=rules.payment_terms_max_days,
            blocked_categories=list(rules.blocked_categories),
            approval_categories=list(rules.approval_categories),
            approval_formats=list(rules.approval_formats),
            notes=rules.notes,
        )
    )
    await session.flush()
    return card
