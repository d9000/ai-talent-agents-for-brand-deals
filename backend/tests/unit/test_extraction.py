import json
from decimal import Decimal

import pytest

from app.agent.extraction import extract_terms
from app.agent.llm_gateway import StubModelGateway
from app.entities.deal import DeliverableRequest
from app.entities.enums import DeliverableKind


def gateway(payload: object) -> StubModelGateway:
    return StubModelGateway(text=json.dumps(payload))


@pytest.mark.asyncio
async def test_extract_terms_parses_valid_payload_and_clamps_numbers() -> None:
    result = await extract_terms(
        gateway(
            {
                "deliverables": [
                    {"kind": "reel", "quantity": -2, "unit_price": "$1,200.00"},
                    {"kind": "unknown", "quantity": 1},
                ],
                "usage_days": -5,
                "payment_terms_days": None,
                "offer_total": "$2,000.00",
            }
        ),
        "We offer $2,000 for a Reel.",
        ("reel", "story_set"),
    )

    assert result is not None
    assert result.deliverables == (
        # quantity is clamped to one; the unknown kind is ignored.
        DeliverableRequest(DeliverableKind.REEL, 1, Decimal("1200.00")),
    )
    assert result.usage_days == 0
    assert result.payment_terms_days == 30
    assert result.offer_total == Decimal("2000.00")


@pytest.mark.asyncio
async def test_extract_terms_accepts_fenced_json_and_story_sets() -> None:
    result = await extract_terms(
        StubModelGateway(text='```json\n{"deliverables": [{"kind": "story_set"}]}\n```'),
        "Three Stories",
        ("reel", "story_set"),
    )

    assert result is not None
    assert result.deliverables[0].kind is DeliverableKind.STORY_SET
    assert result.payment_terms_days == 30


@pytest.mark.asyncio
async def test_extract_terms_handles_invalid_json_and_shape() -> None:
    assert await extract_terms(StubModelGateway(text="not json"), "hi", ("reel",)) is None
    assert (
        await extract_terms(StubModelGateway(text='{"deliverables": "bad"}'), "hi", ("reel",))
        is None
    )
    assert await extract_terms(StubModelGateway(text="[1, 2]"), "hi", ("reel",)) is None


@pytest.mark.asyncio
async def test_extract_terms_returns_none_without_valid_deliverables() -> None:
    assert (
        await extract_terms(
            StubModelGateway(text='{"deliverables": [{"kind": "unknown"}]}'),
            "hi",
            ("reel",),
        )
        is None
    )
    assert (
        await extract_terms(
            StubModelGateway(
                text='{"deliverables": [{"kind": "reel", "unit_price": "not-money"}]}'
            ),
            "hi",
            ("reel",),
        )
        is None
    )
    assert (
        await extract_terms(
            StubModelGateway(text='{"deliverables": []}'),
            "hi",
            ("reel",),
        )
        is None
    )


@pytest.mark.asyncio
async def test_extract_terms_ignores_invalid_offer_total() -> None:
    result = await extract_terms(
        gateway(
            {
                "deliverables": [{"kind": "reel", "quantity": 1}],
                "offer_total": "not-money",
            }
        ),
        "hi",
        ("reel",),
    )

    assert result is not None
    assert result.offer_total is None


def test_term_overrides_apply_durations_and_unlimited_usage() -> None:
    from app.agent.extraction import apply_term_overrides
    from app.entities.deal import DealTerms, DeliverableRequest
    from app.entities.enums import DeliverableKind

    terms = DealTerms(deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),))
    updated = apply_term_overrides(
        terms,
        "We need unlimited usage, 12 months exclusivity, and a launch in 5 days.",
    )

    assert updated.usage_unlimited is True
    assert updated.exclusivity_days == 360
    assert updated.launch_within_days == 5
