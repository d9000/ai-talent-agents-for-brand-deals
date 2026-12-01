from decimal import Decimal

from app.commands.seed_commands import SeedItem, _quote, _terms_hash
from app.entities.enums import DeliverableKind


def test_quote_applies_usage_after_subtotal_for_two_items() -> None:
    totals = _quote(
        (
            SeedItem(DeliverableKind.REEL, Decimal("1200.00"), Decimal("950.00")),
            SeedItem(DeliverableKind.STORY_SET, Decimal("450.00"), Decimal("350.00")),
        ),
        usage_rate=Decimal("30.00"),
        usage_days=30,
        exclusivity_rate=Decimal("25.00"),
        exclusivity_days=0,
    )

    assert totals.subtotal == Decimal("1650.00")
    assert totals.discount == Decimal("0.00")
    assert totals.usage_fee == Decimal("495.00")
    assert totals.exclusivity_fee == Decimal("0.00")
    assert totals.total == Decimal("2145.00")


def test_quote_applies_bundle_discount_before_surcharges() -> None:
    totals = _quote(
        (
            SeedItem(DeliverableKind.REEL, Decimal("1200.00"), Decimal("950.00")),
            SeedItem(DeliverableKind.STORY_SET, Decimal("450.00"), Decimal("350.00")),
            SeedItem(DeliverableKind.TIKTOK, Decimal("1000.00"), Decimal("800.00")),
        ),
        usage_rate=Decimal("30.00"),
        usage_days=30,
        exclusivity_rate=Decimal("25.00"),
        exclusivity_days=0,
    )

    assert totals.subtotal == Decimal("2650.00")
    assert totals.discount == Decimal("265.00")
    assert totals.usage_fee == Decimal("715.50")
    assert totals.total == Decimal("3100.50")


def test_terms_hash_is_stable_across_key_order() -> None:
    first = {"b": 2, "a": 1}
    second = {"a": 1, "b": 2}

    assert _terms_hash(first) == _terms_hash(second)
