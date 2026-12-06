from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Agreement
from app.entities.enums import AgreementStatus


async def create_agreement(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    version: int,
    terms: dict[str, Any],
    terms_hash: str,
    total: Decimal,
    currency: str,
    first_offer_total: Decimal,
    uplift_ratio: Decimal,
) -> Agreement:
    row = Agreement(
        conversation_id=conversation_id,
        version=version,
        terms=terms,
        terms_hash=terms_hash,
        total=total,
        currency=currency,
        first_offer_total=first_offer_total,
        uplift_ratio=uplift_ratio,
        status=AgreementStatus.ACTIVE.value,
    )
    session.add(row)
    await session.flush()
    return row


async def supersede_previous_agreements(
    session: AsyncSession,
    *,
    conversation_id: UUID,
    keep_version: int,
) -> None:
    await session.execute(
        update(Agreement)
        .where(
            Agreement.conversation_id == conversation_id,
            Agreement.version < keep_version,
            Agreement.status == AgreementStatus.ACTIVE.value,
        )
        .values(status=AgreementStatus.SUPERSEDED.value)
    )
    await session.flush()
