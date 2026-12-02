from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import creator_commands
from app.entities.deal import CreatorRules, RateCardItem
from app.entities.enums import DeliverableKind, RateUnit
from app.lib.audit import audit
from app.queries import creator_queries
from app.types.errors import AppError


async def update_voice(
    session: AsyncSession,
    creator_id: UUID,
    *,
    tone: str | None,
    style: str | None,
    emoji_policy: str | None,
    examples: list[str] | None,
) -> None:
    creator = await creator_queries.get_creator(session, creator_id)
    if creator is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Creator not found",
            detail="That creator is not available.",
        )

    voice = await creator_queries.get_voice(session, creator_id)
    if voice is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Voice not found",
            detail="That creator does not have a voice profile yet.",
        )

    await creator_commands.update_voice(
        session,
        voice,
        tone=tone,
        style=style,
        emoji_policy=emoji_policy,
        examples=examples,
    )
    await session.commit()
    audit("creator.voice_updated", actor="creator", creator_id=str(creator_id))


async def update_rate_card(
    session: AsyncSession,
    creator_id: UUID,
    *,
    items: tuple[RateCardItem, ...],
    rules: CreatorRules,
) -> None:
    _validate_rate_card(items, rules)
    current = await creator_queries.get_current_rate_card(session, creator_id)
    version = current.version + 1 if current is not None else 1
    await creator_commands.create_rate_card_version(
        session,
        creator_id=creator_id,
        version=version,
        items=items,
        rules=rules,
    )
    await session.commit()
    audit("creator.rate_card_updated", actor="creator", creator_id=str(creator_id))


async def update_rules(
    session: AsyncSession,
    creator_id: UUID,
    *,
    rules: CreatorRules,
) -> None:
    current = await creator_queries.get_current_rate_card(session, creator_id)
    if current is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            title="Rate card not found",
            detail="That creator has no current rate card.",
        )
    items = await creator_queries.list_rate_card_items(session, current.id)
    drafts = tuple(
        RateCardItem(
            kind=DeliverableKind(item.kind),
            list_price=item.list_price,
            floor_price=item.floor_price,
            unit=RateUnit(item.unit),
        )
        for item in items
    )
    _validate_rate_card(drafts, rules)
    await creator_commands.create_rate_card_version(
        session,
        creator_id=creator_id,
        version=current.version + 1,
        items=drafts,
        rules=rules,
    )
    await session.commit()
    audit("creator.rules_updated", actor="creator", creator_id=str(creator_id))


def _validate_rate_card(items: tuple[RateCardItem, ...], rules: CreatorRules) -> None:
    kinds = [item.kind for item in items]
    if len(set(kinds)) != len(kinds):
        raise AppError(
            status_code=422,
            code="BUSINESS_RULE_VIOLATION",
            title="Duplicate deliverable",
            detail="Each deliverable kind may appear once on a rate card.",
        )
    if any(item.floor_price > item.list_price for item in items):
        raise AppError(
            status_code=422,
            code="BUSINESS_RULE_VIOLATION",
            title="Invalid floor",
            detail="A floor price cannot exceed its list price.",
        )
