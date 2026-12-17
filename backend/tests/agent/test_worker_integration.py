import json
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.agent.llm_gateway import ModelChunk, ModelRequest, ModelResult
from app.agent.providers.errors import ProviderError
from app.agent.worker import recover_running_turns, run_agent_turn
from app.config import Settings
from app.db.models import AgentRun, Approval, Message
from app.db.session import session_factory
from app.lib.event_bus import event_bus
from app.queries import conversation_queries, creator_queries
from app.workflows import conversation_workflows


class FakeGateway:
    def __init__(self, extraction: object, draft: str = "Here is my reply.") -> None:
        self.extraction = extraction
        self.draft = draft

    async def complete(self, request: ModelRequest) -> ModelResult:
        system = request.messages[0].content
        text = (
            json.dumps(self.extraction) if "extract structured deal terms" in system else self.draft
        )
        return ModelResult(
            text=text,
            tool_calls=(),
            provider="deepseek",
            model="fake-model",
            effort=request.effort,
            prompt_tokens=20,
            cached_input_tokens=0,
            completion_tokens=10,
            cost_usd=Decimal("0.0001"),
            latency_ms=12,
        )

    async def stream(self, request: ModelRequest):
        result = await self.complete(request)
        midpoint = len(result.text) // 2
        yield ModelChunk(
            text=result.text[:midpoint],
            provider=result.provider,
            model=result.model,
        )
        yield ModelChunk(
            text=result.text[midpoint:],
            provider=result.provider,
            model=result.model,
        )
        yield ModelChunk(
            done=True,
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            cost_usd=result.cost_usd,
            latency_ms=result.latency_ms,
        )


class FailingGateway:
    async def complete(self, request: ModelRequest) -> ModelResult:
        raise ProviderError("fake", "provider down", status_code=503, retryable=True)

    async def stream(self, request: ModelRequest):
        raise AssertionError("stream should not be called")


def settings() -> Settings:
    return Settings(_env_file=None, app_env="test")


async def _start(*, body: str, brand: str | None = None) -> tuple:
    async with session_factory() as session:
        creator = (await creator_queries.list_creators(session))[0]
        result = await conversation_workflows.start_conversation(
            session,
            settings(),
            creator_id=creator.id,
            brand_name=brand or f"Worker Brand {uuid4()}",
            body=body,
            client_message_id=f"worker-{uuid4()}",
        )
    return result


@pytest.mark.asyncio
async def test_worker_persists_below_floor_approval_and_agent_message() -> None:
    start = await _start(body="We can offer $900 for a reel with 30 days usage.")
    gateway = FakeGateway(
        {
            "deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "900.00"}],
            "usage_days": 30,
            "payment_terms_days": 30,
        }
    )
    queue, _ = event_bus.subscribe(start.conversation_id)

    await run_agent_turn(start.conversation_id, start.agent_run_id, gateway=gateway)
    events = []
    while not queue.empty():
        events.append(queue.get_nowait())

    async with session_factory() as session:
        conversation = await conversation_queries.get_conversation(session, start.conversation_id)
        run = await session.get(AgentRun, start.agent_run_id)
        approvals = (
            await session.scalars(
                select(Approval).where(Approval.conversation_id == start.conversation_id)
            )
        ).all()
        messages = (
            await session.scalars(
                select(Message).where(Message.conversation_id == start.conversation_id)
            )
        ).all()

    assert conversation is not None
    assert conversation.status == "awaiting_creator"
    assert conversation.needs_attention is True
    assert conversation.priority_score > 0
    assert run is not None and run.status == "completed"
    assert run.fallback_used is False
    assert len(approvals) == 1
    assert approvals[0].reason_code == "BELOW_FLOOR"
    assert approvals[0].status == "pending"
    assert any(message.author == "agent" for message in messages)
    agent_message = next(message for message in messages if message.author == "agent")
    assert agent_message.provider == "deepseek"
    assert agent_message.model == "deepseek-chat"
    assert "needs the creator's approval" in agent_message.body
    delta_events = [event for event in events if event["event"] == "message.delta"]
    assert delta_events == []
    started = [event for event in events if event["event"] == "message.started"]
    assert started == []
    completed = next(event for event in events if event["event"] == "message.completed")
    assert completed["data"]["message_id"] == str(agent_message.id)
    _, history = event_bus.subscribe(start.conversation_id)
    assert all(event["event"] not in {"message.started", "message.delta"} for event in history)


@pytest.mark.asyncio
async def test_worker_closes_agreement_and_is_idempotent_on_rerun() -> None:
    start = await _start(body="We can offer $1,200 for a reel with 30 days usage.")
    gateway = FakeGateway(
        {
            "deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "1200.00"}],
            "usage_days": 30,
            "payment_terms_days": 30,
        }
    )

    await run_agent_turn(start.conversation_id, start.agent_run_id, gateway=gateway)
    async with session_factory() as session:
        sent = await conversation_workflows.send_message(
            session,
            settings(),
            conversation_id=start.conversation_id,
            body="We accept the $1,560 total for the reel with 30 days usage.",
            client_message_id=f"accept-{uuid4()}",
        )
    await run_agent_turn(start.conversation_id, sent.agent_run_id, gateway=gateway)
    await run_agent_turn(start.conversation_id, sent.agent_run_id, gateway=gateway)

    async with session_factory() as session:
        conversation = await conversation_queries.get_conversation(session, start.conversation_id)
        agreements = await conversation_queries.list_agreements(
            session,
            conversation.creator_id,
            limit=100,
            offset=0,
        )
        run = await session.get(AgentRun, start.agent_run_id)

    assert conversation is not None
    assert conversation.status == "closed"
    assert run is not None and run.status == "completed"
    matches = [
        agreement for agreement in agreements if agreement.conversation_id == start.conversation_id
    ]
    assert len(matches) == 1
    assert matches[0].total == Decimal("1560.00")


@pytest.mark.asyncio
async def test_worker_falls_back_to_previous_deal_sheet_terms_on_bad_extraction() -> None:
    start = await _start(body="We can offer $1,200 for a reel with 30 days usage.")
    await run_agent_turn(
        start.conversation_id,
        start.agent_run_id,
        gateway=FakeGateway(
            {
                "deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "1200.00"}],
                "usage_days": 30,
            }
        ),
    )

    async with session_factory() as session:
        follow_up = await conversation_workflows.send_message(
            session,
            settings(),
            conversation_id=start.conversation_id,
            body="Can you do $1,000?",
            client_message_id=f"follow-{uuid4()}",
        )

    await run_agent_turn(
        start.conversation_id,
        follow_up.agent_run_id,
        gateway=FakeGateway("not valid json", draft="Let me check that."),
    )

    async with session_factory() as session:
        conversation = await conversation_queries.get_conversation(session, start.conversation_id)
        run = await session.get(AgentRun, follow_up.agent_run_id)

    assert conversation is not None
    assert conversation.status == "negotiating"
    assert run is not None and run.status == "completed"


@pytest.mark.asyncio
async def test_worker_marks_run_failed_on_provider_error() -> None:
    start = await _start(body="We can offer $1,200 for a reel.")

    await run_agent_turn(
        start.conversation_id,
        start.agent_run_id,
        gateway=FailingGateway(),
    )

    async with session_factory() as session:
        run = await session.get(AgentRun, start.agent_run_id)

    assert run is not None
    assert run.status == "failed"
    assert run.error_code == "MODEL_UNAVAILABLE"


@pytest.mark.asyncio
async def test_worker_publishes_reset_when_fallback_restarts_partial_stream() -> None:
    start = await _start(body="We can offer $1,200 for a reel with 30 days usage.")

    class ResettingGateway(FakeGateway):
        async def stream(self, request: ModelRequest):
            system = request.messages[0].content
            if "extract structured deal terms" in system:
                yield ModelChunk(
                    text=json.dumps(self.extraction), provider="deepseek", model="fake-model"
                )
                yield ModelChunk(done=True, provider="deepseek", model="fake-model")
                return
            yield ModelChunk(text="partial draft", provider="deepseek", model="fake-model")
            yield ModelChunk(reset=True, provider="deepseek")
            yield ModelChunk(text="retried draft", provider="deepseek", model="fake-model")
            yield ModelChunk(
                done=True,
                provider="deepseek",
                model="fake-model",
                prompt_tokens=10,
                completion_tokens=5,
                cost_usd=Decimal("0.0001"),
            )

    gateway = ResettingGateway(
        {
            "deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "1200.00"}],
            "usage_days": 30,
        },
        draft="retried draft",
    )
    queue, _ = event_bus.subscribe(start.conversation_id)

    await run_agent_turn(start.conversation_id, start.agent_run_id, gateway=gateway)
    events = []
    while not queue.empty():
        events.append(queue.get_nowait())

    assert any(event["event"] == "message.reset" for event in events)
    async with session_factory() as session:
        messages = await conversation_queries.list_messages(
            session, start.conversation_id, limit=20, offset=0
        )
    agent_messages = [message for message in messages if message.author == "agent"]
    assert agent_messages[-1].body == "retried draft"


@pytest.mark.asyncio
async def test_recovery_resumes_a_running_agent_run() -> None:
    from sqlalchemy import update

    from app.db.models import AgentRun

    async with session_factory() as session:
        await session.execute(
            update(AgentRun).where(AgentRun.status == "running").values(status="failed")
        )
        await session.commit()

    start = await _start(body="We can offer $1,200 for a reel with 30 days usage.")
    recovered = await recover_running_turns(
        gateway=FakeGateway(
            {
                "deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "1200.00"}],
                "usage_days": 30,
            },
            draft="Recovered reply.",
        ),
        settings=settings(),
        wait=True,
    )

    async with session_factory() as session:
        run = await session.get(AgentRun, start.agent_run_id)
        messages = await conversation_queries.list_messages(
            session, start.conversation_id, limit=20, offset=0
        )

    assert start.agent_run_id in recovered
    assert run is not None and run.status == "completed"
    assert any(
        message.author == "agent" and message.body == "Recovered reply." for message in messages
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "extraction"),
    [
        (
            "We can't accept $1,200 for a Reel.",
            {"deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "1200.00"}]},
        ),
        (
            "This is Lucía. I accept $500 for a Reel.",
            {"deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "500.00"}]},
        ),
        (
            "Can you recap what we agreed? We discussed $1,200 for a Reel.",
            {"deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "1200.00"}]},
        ),
    ],
)
async def test_unsafe_acceptance_never_closes(body: str, extraction: dict) -> None:
    start = await _start(body=body)
    gateway = FakeGateway(extraction, draft="Thanks for the note.")
    await run_agent_turn(start.conversation_id, start.agent_run_id, gateway=gateway)

    async with session_factory() as session:
        conversation = await conversation_queries.get_conversation(session, start.conversation_id)
        agreements = await conversation_queries.list_agreements(
            session, conversation.creator_id, limit=100, offset=0
        )
    assert conversation is not None
    assert conversation.status != "closed"
    assert not [item for item in agreements if item.conversation_id == start.conversation_id]
