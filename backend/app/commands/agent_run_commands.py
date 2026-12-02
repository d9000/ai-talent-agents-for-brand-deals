from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AgentRun
from app.entities.enums import AgentRunStatus


async def complete_run(
    session: AsyncSession,
    run: AgentRun,
    *,
    provider: str,
    model: str,
    effort: str,
    fallback_used: bool,
    fallback_reason: str | None,
    prompt_tokens: int,
    cached_input_tokens: int,
    completion_tokens: int,
    reasoning_tokens: int,
    cost_usd: Decimal,
    ttft_ms: int,
    latency_ms: int,
) -> None:
    run.status = AgentRunStatus.COMPLETED.value
    run.provider = provider
    run.model = model
    run.effort = effort
    run.fallback_used = fallback_used
    run.fallback_reason = fallback_reason
    run.prompt_tokens = prompt_tokens
    run.cached_input_tokens = cached_input_tokens
    run.completion_tokens = completion_tokens
    run.reasoning_tokens = reasoning_tokens
    run.cost_usd = cost_usd
    run.ttft_ms = ttft_ms
    run.latency_ms = latency_ms
    run.finished_at = datetime.now(tz=UTC)
    await session.flush()


async def fail_run(
    session: AsyncSession,
    run: AgentRun,
    *,
    error_code: str,
) -> None:
    run.status = AgentRunStatus.FAILED.value
    run.error_code = error_code
    run.finished_at = datetime.now(tz=UTC)
    await session.flush()
