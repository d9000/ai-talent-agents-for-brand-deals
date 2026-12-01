from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ActiveDeal,
    Creator,
    CreatorRule,
    CreatorVoice,
    RateCard,
    RateCardItem,
)


async def list_creators(session: AsyncSession) -> Sequence[Creator]:
    return (await session.scalars(select(Creator).order_by(Creator.display_name))).all()


async def get_creator(session: AsyncSession, creator_id: UUID) -> Creator | None:
    return await session.get(Creator, creator_id)


async def get_current_rate_card(
    session: AsyncSession,
    creator_id: UUID,
) -> RateCard | None:
    return await session.scalar(
        select(RateCard).where(
            RateCard.creator_id == creator_id,
            RateCard.is_current.is_(True),
        )
    )


async def list_rate_card_items(
    session: AsyncSession,
    rate_card_id: UUID,
) -> Sequence[RateCardItem]:
    return (
        await session.scalars(
            select(RateCardItem)
            .where(RateCardItem.rate_card_id == rate_card_id)
            .order_by(RateCardItem.kind)
        )
    ).all()


async def get_rules(
    session: AsyncSession,
    rate_card_id: UUID,
) -> CreatorRule | None:
    return await session.scalar(select(CreatorRule).where(CreatorRule.rate_card_id == rate_card_id))


async def get_voice(session: AsyncSession, creator_id: UUID) -> CreatorVoice | None:
    return await session.scalar(select(CreatorVoice).where(CreatorVoice.creator_id == creator_id))


async def list_active_deals(
    session: AsyncSession,
    creator_id: UUID,
) -> Sequence[ActiveDeal]:
    return (
        await session.scalars(
            select(ActiveDeal)
            .where(ActiveDeal.creator_id == creator_id)
            .order_by(ActiveDeal.ends_at)
        )
    ).all()
