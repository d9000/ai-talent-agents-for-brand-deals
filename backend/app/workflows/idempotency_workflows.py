from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import idempotency_commands
from app.queries import idempotency_queries
from app.types.errors import AppError


async def replay(
    session: AsyncSession,
    *,
    scope: str,
    key: str,
    payload_hash: str,
) -> dict[str, Any] | None:
    existing = await idempotency_queries.get_key(session, scope, key)
    if existing is None:
        return None
    if existing.request_hash != payload_hash:
        raise AppError(
            status_code=409,
            code="IDEMPOTENCY_CONFLICT",
            title="Idempotency conflict",
            detail="That idempotency key was used with a different request.",
        )
    if existing.response_body is None:
        raise AppError(
            status_code=409,
            code="IDEMPOTENCY_CONFLICT",
            title="Request in progress",
            detail="That idempotency key is already in use.",
        )
    return existing.response_body


async def remember(
    session: AsyncSession,
    *,
    scope: str,
    key: str,
    payload_hash: str,
    status: int,
    response_body: dict[str, Any],
) -> None:
    await idempotency_commands.save_key(
        session,
        scope=scope,
        key=key,
        request_hash=payload_hash,
        status=status,
        response_body=response_body,
        expires_at=datetime.now(tz=UTC) + timedelta(hours=24),
    )
    await session.commit()
