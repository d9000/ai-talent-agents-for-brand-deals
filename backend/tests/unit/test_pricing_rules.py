from decimal import Decimal

import pytest

from app.entities.deal import DealTerms, DeliverableRequest
from app.entities.enums import DeliverableKind
from app.rules.pricing_rules import quote_deal


def test_quote_two_deliverables_with_usage(deal_terms, rate_card, creator_context) -> None:
    quote = quote_deal(deal_terms, rate_card, creator_context.rules)

    assert quote.subtotal == Decimal("1650.00")
    assert quote.discount == Decimal("0.00")
    assert quote.usage_fee == Decimal("495.00")
    assert quote.total == Decimal("2145.00")
    assert quote.rate_card_version == 1


def test_quote_three_deliverables_applies_bundle_discount(rate_card, creator_context) -> None:
    terms = DealTerms(
        deliverables=(
            DeliverableRequest(DeliverableKind.REEL, 1),
            DeliverableRequest(DeliverableKind.STORY_SET, 1),
            DeliverableRequest(DeliverableKind.TIKTOK, 1),
        ),
        usage_days=30,
        payment_terms_days=30,
    )

    quote = quote_deal(terms, rate_card, creator_context.rules)

    assert quote.subtotal == Decimal("2650.00")
    assert quote.discount == Decimal("265.00")
    assert quote.usage_fee == Decimal("715.50")
    assert quote.total == Decimal("3100.50")


def test_quote_uses_negotiated_unit_price(rate_card, creator_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1, Decimal("900.00")),),
        usage_days=30,
    )

    quote = quote_deal(terms, rate_card, creator_context.rules)

    assert quote.lines[0].unit_price == Decimal("900.00")
    assert quote.lines[0].floor_price == Decimal("950.00")
    assert quote.subtotal == Decimal("900.00")
    assert quote.usage_fee == Decimal("270.00")
    assert quote.total == Decimal("1170.00")


def test_quote_rejects_unknown_deliverable(rate_card, creator_context) -> None:
    terms = DealTerms(deliverables=(DeliverableRequest(DeliverableKind.YT_SHORT, 1),))

    with pytest.raises(ValueError, match="not on the rate card"):
        quote_deal(terms, rate_card, creator_context.rules)
