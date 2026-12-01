from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuthSession, Creator


async def get_session_by_token_hash(
    session: AsyncSession,
    token_hash: str,
) -> AuthSession | None:
    return await session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))


async def get_session_by_id(
    session: AsyncSession,
    session_id: UUID,
) -> AuthSession | None:
    return await session.get(AuthSession, session_id)


async def get_creator_by_id(
    session: AsyncSession,
    creator_id: UUID,
) -> Creator | None:
    return await session.get(Creator, creator_id)
