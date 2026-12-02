from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuthSession
from app.entities.auth import ActingRole


async def create_session(
    session: AsyncSession,
    *,
    username: str,
    token_hash: str,
    csrf_token: str,
    last_seen_at: datetime,
    expires_at: datetime,
    user_agent: str | None = None,
    ip: str | None = None,
) -> AuthSession:
    row = AuthSession(
        username=username,
        token_hash=token_hash,
        acting_role="brand",
        acting_creator_id=None,
        csrf_token=csrf_token,
        last_seen_at=last_seen_at,
        expires_at=expires_at,
        user_agent=user_agent,
        ip=ip,
    )
    session.add(row)
    await session.flush()
    return row


async def revoke_session(
    session: AsyncSession,
    row: AuthSession,
    revoked_at: datetime,
) -> None:
    row.revoked_at = revoked_at
    await session.flush()


async def touch_session(
    session: AsyncSession,
    row: AuthSession,
    seen_at: datetime,
) -> None:
    row.last_seen_at = seen_at
    await session.flush()


async def update_acting(
    session: AsyncSession,
    row: AuthSession,
    acting_role: ActingRole,
    acting_creator_id: UUID | None,
) -> None:
    row.acting_role = acting_role
    row.acting_creator_id = acting_creator_id
    await session.flush()
