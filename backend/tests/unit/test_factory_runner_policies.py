from uuid import uuid4

import pytest

from app.agent.llm_gateway import StubModelGateway
from app.agent.providers.factory import build_gateway
from app.agent.providers.fallback import FallbackGateway
from app.agent.providers.gemini import GeminiGateway
from app.agent.providers.openai import OpenAIGateway
from app.agent.runner import GraphAgentRunner, StubAgentRunner
from app.config import Settings
from app.entities.auth import Principal
from app.policies.access_policies import (
    can_see_floor,
    require_brand,
    require_creator_or_brand_for_creator,
    require_creator_scope,
)
from app.types.errors import AppError
from app.types.result import Err, Ok


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, app_env="test", **overrides)


@pytest.mark.asyncio
async def test_factory_builds_fallback_primary_and_fallback_only() -> None:
    both = build_gateway(
        _settings(
            openai_api_key="openai-key",
            gemini_api_key="gemini-key",
            llm_primary_model="gpt-test",
            llm_fallback_model="gemini-test",
        )
    )
    assert isinstance(both, FallbackGateway)

    primary = build_gateway(
        _settings(
            openai_api_key="openai-key",
            gemini_api_key="",
            llm_primary_model="gpt-test",
        )
    )
    assert isinstance(primary, OpenAIGateway)

    fallback = build_gateway(
        _settings(
            openai_api_key="",
            gemini_api_key="gemini-key",
            llm_fallback_model="gemini-test",
        )
    )
    assert isinstance(fallback, GeminiGateway)

    assert (
        build_gateway(
            _settings(
                openai_api_key="", gemini_api_key="", llm_primary_model="", llm_fallback_model=""
            )
        )
        is None
    )


@pytest.mark.asyncio
async def test_stub_runner_delegates_to_gateway() -> None:
    gateway = StubModelGateway(text="runner reply")
    state = {
        "messages": [],
        "effort": "low",
        "conversation_id": None,
        "creator_id": None,
        "brand_id": None,
        "inbound_message_id": None,
    }

    stub = StubAgentRunner(gateway)
    result = await stub.run(state)  # type: ignore[arg-type]
    resumed = await stub.resume(state)  # type: ignore[arg-type]
    assert result["draft"] == "runner reply"
    assert resumed["draft"] == "runner reply"


@pytest.mark.asyncio
async def test_graph_runner_delegates_to_graph(
    creator_context, conversation_context, deal_terms
) -> None:
    gateway = StubModelGateway(text="runner reply")
    state = {
        "messages": [],
        "effort": "low",
        "inbound_body": "We can offer $800 for a Reel.",
        "creator_context": creator_context,
        "conversation_context": conversation_context,
        "deal_terms": deal_terms,
    }

    runner = GraphAgentRunner(gateway)
    result = await runner.run(state)  # type: ignore[arg-type]
    resumed = await runner.resume(state)  # type: ignore[arg-type]
    assert result["draft"] == "runner reply"
    assert resumed["draft"] == "runner reply"


def test_access_policies_allow_and_deny_expected_scopes() -> None:
    brand = Principal(
        session_id=uuid4(),
        username="demo",
        acting_role="brand",
        acting_creator_id=None,
        csrf_token="csrf",
    )
    creator_id = uuid4()
    creator = Principal(
        session_id=uuid4(),
        username="demo",
        acting_role="creator",
        acting_creator_id=creator_id,
        csrf_token="csrf",
    )

    require_brand(brand)
    require_creator_scope(creator, creator_id)
    require_creator_or_brand_for_creator(brand, creator_id)
    require_creator_or_brand_for_creator(creator, creator_id)
    assert can_see_floor(creator) is True
    assert can_see_floor(brand) is False

    with pytest.raises(AppError) as brand_only:
        require_brand(creator)
    assert brand_only.value.code == "FORBIDDEN"

    with pytest.raises(AppError):
        require_creator_scope(brand, creator_id)
    with pytest.raises(AppError):
        require_creator_or_brand_for_creator(creator, uuid4())


def test_result_types() -> None:
    ok = Ok("value")
    err = Err("CODE", "message")

    assert ok.value == "value"
    assert err.code == "CODE"
    assert err.message == "message"
