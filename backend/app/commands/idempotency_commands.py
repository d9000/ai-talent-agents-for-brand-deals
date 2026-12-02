from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IdempotencyKey


async def save_key(
    session: AsyncSession,
    *,
    scope: str,
    key: str,
    request_hash: str,
    status: int,
    response_body: dict[str, Any],
    expires_at: datetime,
) -> IdempotencyKey:
    row = IdempotencyKey(
        scope=scope,
        key=key,
        request_hash=request_hash,
        status=status,
        response_body=response_body,
        expires_at=expires_at,
    )
    session.add(row)
    await session.flush()
    return row
