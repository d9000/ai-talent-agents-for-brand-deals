import os
from decimal import Decimal
from uuid import UUID

import pytest

from app.entities.conversation import ConversationContext
from app.entities.creator import CreatorContext, CreatorVoice
from app.entities.deal import (
    CreatorRules,
    DealTerms,
    DeliverableRequest,
    RateCard,
    RateCardItem,
)
from app.entities.enums import DeliverableKind, RateUnit
from app.lib.rate_limit import rate_limiter

os.environ.setdefault("APP_ENV", "test")
os.environ["OPENAI_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    rate_limiter.reset()


@pytest.fixture
def rate_card() -> RateCard:
    return RateCard(
        version=1,
        items={
            DeliverableKind.REEL: RateCardItem(
                DeliverableKind.REEL,
                Decimal("1200.00"),
                Decimal("950.00"),
                RateUnit.DELIVERABLE,
            ),
            DeliverableKind.STORY_SET: RateCardItem(
                DeliverableKind.STORY_SET,
                Decimal("450.00"),
                Decimal("350.00"),
                RateUnit.SET,
            ),
            DeliverableKind.TIKTOK: RateCardItem(
                DeliverableKind.TIKTOK,
                Decimal("1000.00"),
                Decimal("800.00"),
                RateUnit.VIDEO,
            ),
        },
    )


@pytest.fixture
def creator_context(rate_card) -> CreatorContext:
    return CreatorContext(
        creator_id=UUID("11111111-1111-1111-1111-111111111111"),
        display_name="Lucía Ferraro",
        currency="USD",
        rate_card=rate_card,
        rules=CreatorRules(
            usage_rate_pct=Decimal("30.00"),
            usage_max_days=90,
            exclusivity_rate_pct=Decimal("25.00"),
            exclusivity_max_days=60,
            bundle_min_items=3,
            bundle_discount_pct=Decimal("10.00"),
            payment_terms_max_days=30,
            blocked_categories=("alcohol", "betting", "fast food"),
            approval_categories=("dietary supplement",),
            approval_formats=("product-only collaboration",),
        ),
        voice=CreatorVoice(
            tone="warm and upbeat",
            style="short messages, occasional emoji",
            emoji_policy="occasional",
            examples=("Thanks for thinking of me!",),
        ),
        active_deals=(),
    )


@pytest.fixture
def conversation_context() -> ConversationContext:
    return ConversationContext(
        conversation_id=UUID("22222222-2222-2222-2222-222222222222"),
        brand_name="Northwind",
    )


@pytest.fixture
def deal_terms() -> DealTerms:
    return DealTerms(
        deliverables=(
            DeliverableRequest(DeliverableKind.REEL, 1),
            DeliverableRequest(DeliverableKind.STORY_SET, 1),
        ),
        usage_days=30,
        exclusivity_days=0,
        payment_terms_days=30,
    )
