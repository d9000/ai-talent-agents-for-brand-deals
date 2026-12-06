import json
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.agent.llm_gateway import ModelChunk, ModelRequest, ModelResult
from app.agent.worker import run_agent_turn
from app.config import Settings
from app.db.models import AgentRun, Approval
from app.db.session import session_factory
from app.entities.enums import ApprovalDecisionType
from app.queries import conversation_queries, creator_queries
from app.workflows import approval_workflows, conversation_workflows


class FakeGateway:
    def __init__(self, extraction: object, draft: str) -> None:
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
            provider="openai",
            model="fake-model",
            effort=request.effort,
            prompt_tokens=20,
            completion_tokens=10,
            cost_usd=Decimal("0.0001"),
        )

    async def stream(self, request: ModelRequest):
        result = await self.complete(request)
        midpoint = len(result.text) // 2
        yield ModelChunk(text=result.text[:midpoint], provider=result.provider, model=result.model)
        yield ModelChunk(text=result.text[midpoint:], provider=result.provider, model=result.model)
        yield ModelChunk(
            done=True,
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            cost_usd=result.cost_usd,
        )


def settings() -> Settings:
    return Settings(_env_file=None, app_env="test")


async def _start_with_approval() -> tuple[UUID, UUID, UUID]:
    async with session_factory() as session:
        creator = (await creator_queries.list_creators(session))[0]
        start = await conversation_workflows.start_conversation(
            session,
            settings(),
            creator_id=creator.id,
            brand_name=f"Resume Brand {uuid4()}",
            body="We can offer $900 for a reel with 30 days usage.",
            client_message_id=f"resume-{uuid4()}",
        )
    await run_agent_turn(
        start.conversation_id,
        start.agent_run_id,
        gateway=FakeGateway(
            {
                "deliverables": [{"kind": "reel", "quantity": 1, "unit_price": "900.00"}],
                "usage_days": 30,
                "payment_terms_days": 30,
            },
            draft="I need to check with the creator.",
        ),
    )
    async with session_factory() as session:
        approval = await session.scalar(
            select(Approval).where(Approval.conversation_id == start.conversation_id)
        )
    assert approval is not None
    return start.conversation_id, approval.id, start.agent_run_id


async def _decide_and_resume(
    conversation_id: UUID,
    approval_id: UUID,
    decision: ApprovalDecisionType,
    free_text: str | None,
    draft: str,
) -> tuple[UUID, str, int]:
    async with session_factory() as session:
        result = await approval_workflows.decide(
            session,
            approval_id,
            decision,
            free_text,
            settings=settings(),
        )
    assert result.conversation_id == conversation_id
    await run_agent_turn(
        conversation_id,
        result.agent_run_id,
        gateway=FakeGateway({}, draft=draft),
    )
    async with session_factory() as session:
        conversation = await conversation_queries.get_conversation(session, conversation_id)
        run = await session.get(AgentRun, result.agent_run_id)
        messages = await conversation_queries.list_messages(
            session, conversation_id, limit=20, offset=0
        )
        agreements = await conversation_queries.list_agreements(
            session,
            conversation.creator_id,
            limit=100,
            offset=0,
        )
    assert conversation is not None
    assert run is not None and run.status == "completed"
    assert any(message.author == "creator" for message in messages)
    assert any(message.author == "agent" for message in messages)
    matching_agreements = [a for a in agreements if a.conversation_id == conversation_id]
    return result.agent_run_id, conversation.status, len(matching_agreements)


@pytest.mark.asyncio
async def test_approved_escalation_resumes_and_closes() -> None:
    conversation_id, approval_id, _ = await _start_with_approval()

    _, status, agreements = await _decide_and_resume(
        conversation_id,
        approval_id,
        ApprovalDecisionType.APPROVE,
        None,
        draft="Confirmed. I will record the agreement.",
    )

    assert status == "closed"
    assert agreements == 1
    async with session_factory() as session:
        approval = await session.get(Approval, approval_id)
        run = await session.scalar(
            select(AgentRun)
            .where(AgentRun.conversation_id == conversation_id)
            .order_by(AgentRun.started_at.desc())
        )
    assert approval is not None and approval.status == "approved"
    assert run is not None and run.fallback_used is False


@pytest.mark.asyncio
async def test_rejected_escalation_resumes_without_closing() -> None:
    conversation_id, approval_id, _ = await _start_with_approval()

    _, status, agreements = await _decide_and_resume(
        conversation_id,
        approval_id,
        ApprovalDecisionType.REJECT,
        None,
        draft="I can't accept those terms. The quote stays where it is.",
    )

    assert status == "negotiating"
    assert agreements == 0
    async with session_factory() as session:
        approval = await session.get(Approval, approval_id)
        resumed_messages = await conversation_queries.list_messages(
            session, conversation_id, limit=20, offset=0
        )
    assert approval is not None and approval.status == "rejected"
    assert any(
        message.client_message_id and message.client_message_id.startswith("approval-resume:")
        for message in resumed_messages
    )


@pytest.mark.asyncio
async def test_instruction_resumes_without_closing() -> None:
    conversation_id, approval_id, _ = await _start_with_approval()

    _, status, agreements = await _decide_and_resume(
        conversation_id,
        approval_id,
        ApprovalDecisionType.INSTRUCT,
        "Hold the fee and remove exclusivity.",
        draft="I can hold the fee if we remove exclusivity.",
    )

    assert status == "negotiating"
    assert agreements == 0


@pytest.mark.asyncio
async def test_post_close_change_requires_approval_and_supersedes_agreement() -> None:
    conversation_id, approval_id, _ = await _start_with_approval()
    await _decide_and_resume(
        conversation_id,
        approval_id,
        ApprovalDecisionType.APPROVE,
        None,
        draft="Confirmed. I will record the agreement.",
    )

    async with session_factory() as session:
        follow_up = await conversation_workflows.send_message(
            session,
            settings(),
            conversation_id=conversation_id,
            body="Can we add a Story for $1,400 total?",
            client_message_id=f"post-close-{uuid4()}",
        )

    await run_agent_turn(
        conversation_id,
        follow_up.agent_run_id,
        gateway=FakeGateway(
            {
                "deliverables": [
                    {"kind": "reel", "quantity": 1, "unit_price": "1200.00"},
                    {"kind": "story_set", "quantity": 1, "unit_price": "450.00"},
                ],
                "usage_days": 0,
            },
            draft="I need to check the added scope with the creator.",
        ),
    )

    async with session_factory() as session:
        pending = await session.scalar(
            select(Approval).where(
                Approval.conversation_id == conversation_id,
                Approval.status == "pending",
            )
        )
    assert pending is not None
    assert pending.reason_code == "POST_CLOSE_CHANGE"

    await _decide_and_resume(
        conversation_id,
        pending.id,
        ApprovalDecisionType.APPROVE,
        None,
        draft="Confirmed. I will record the amended agreement.",
    )

    async with session_factory() as session:
        agreements = await conversation_queries.list_agreements(
            session,
            (await conversation_queries.get_conversation(session, conversation_id)).creator_id,
            limit=100,
            offset=0,
        )
        matching = sorted(
            (agreement for agreement in agreements if agreement.conversation_id == conversation_id),
            key=lambda agreement: agreement.version,
        )
    assert [agreement.version for agreement in matching] == [1, 2]
    assert matching[0].status == "superseded"
    assert matching[1].status == "active"
