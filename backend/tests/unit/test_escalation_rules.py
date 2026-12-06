from decimal import Decimal

from app.entities.agent import ApprovalSnapshot
from app.entities.deal import DealTerms, DeliverableRequest
from app.entities.enums import (
    ApprovalReasonCode,
    ApprovalStatus,
    DeliverableKind,
)
from app.rules.close_rules import evaluate_close
from app.rules.escalation_rules import evaluate_policy
from app.rules.terms_rules import terms_hash


def _below_floor_terms() -> DealTerms:
    return DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1, Decimal("900.00")),),
        usage_days=30,
        payment_terms_days=30,
    )


def test_policy_requests_approval_below_floor(rate_card, creator_context) -> None:
    policy = evaluate_policy(_below_floor_terms(), rate_card, creator_context.rules)

    assert policy.within_rules is False
    assert ApprovalReasonCode.BELOW_FLOOR in policy.approval_reasons


def test_policy_requests_approval_for_caps_and_payment(rate_card, creator_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        usage_days=91,
        exclusivity_days=61,
        payment_terms_days=31,
    )

    policy = evaluate_policy(terms, rate_card, creator_context.rules)

    assert ApprovalReasonCode.USAGE_CAP in policy.approval_reasons
    assert ApprovalReasonCode.EXCLUSIVITY_CAP in policy.approval_reasons
    assert ApprovalReasonCode.PAYMENT_TERMS in policy.approval_reasons


def test_policy_blocks_category(rate_card, creator_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        categories=("Betting",),
    )

    policy = evaluate_policy(terms, rate_card, creator_context.rules)

    assert policy.blocked is True
    assert policy.blocked_reason == "blocked category: betting"


def test_close_requires_matching_approved_terms(rate_card, creator_context) -> None:
    terms = _below_floor_terms()

    denied = evaluate_close(terms, rate_card, creator_context.rules, None)
    assert denied.allowed is False
    assert denied.requires_approval is True

    pending = ApprovalSnapshot(
        reason_code=ApprovalReasonCode.BELOW_FLOOR,
        terms=terms,
        terms_hash=terms_hash(terms),
        status=ApprovalStatus.PENDING,
        recommendation="Check with the creator.",
    )
    still_denied = evaluate_close(terms, rate_card, creator_context.rules, pending)
    assert still_denied.allowed is False

    approved = ApprovalSnapshot(
        reason_code=ApprovalReasonCode.BELOW_FLOOR,
        terms=terms,
        terms_hash=terms_hash(terms),
        status=ApprovalStatus.APPROVED,
        recommendation="Check with the creator.",
    )
    allowed = evaluate_close(terms, rate_card, creator_context.rules, approved)
    assert allowed.allowed is True
    assert allowed.requires_approval is True


def test_close_denies_stale_approval(rate_card, creator_context) -> None:
    terms = _below_floor_terms()
    other_terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1, Decimal("850.00")),),
        usage_days=30,
    )
    approval = ApprovalSnapshot(
        reason_code=ApprovalReasonCode.BELOW_FLOOR,
        terms=other_terms,
        terms_hash=terms_hash(other_terms),
        status=ApprovalStatus.APPROVED,
        recommendation="Check with the creator.",
    )

    decision = evaluate_close(terms, rate_card, creator_context.rules, approval)

    assert decision.allowed is False
    assert "approval_stale_terms" in decision.reasons


def test_close_allows_in_policy_terms_without_approval(rate_card, creator_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        usage_days=30,
        payment_terms_days=30,
    )

    decision = evaluate_close(terms, rate_card, creator_context.rules, None)

    assert decision.allowed is True
    assert decision.requires_approval is False


def test_policy_blocks_active_exclusivity(rate_card, creator_context) -> None:
    from datetime import date

    from app.entities.creator import ActiveDealContext

    deal = ActiveDealContext(
        brand_name="Hidra",
        category="sports drinks",
        exclusivity_scope="sports drinks",
        ends_at=date(2027, 1, 15),
    )
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        categories=("sports drinks",),
    )

    policy = evaluate_policy(
        terms,
        rate_card,
        creator_context.rules,
        active_deals=(deal,),
    )

    assert policy.blocked is True
    assert policy.blocked_reason == "active exclusivity: Hidra (sports drinks)"


def test_policy_requires_approval_for_dedicated_youtube(rate_card) -> None:
    from app.entities.deal import CreatorRules, RateCard, RateCardItem
    from app.entities.enums import RateUnit

    card = RateCard(
        version=1,
        items={
            DeliverableKind.YT_DEDICATED: RateCardItem(
                DeliverableKind.YT_DEDICATED,
                Decimal("9000.00"),
                Decimal("7500.00"),
                RateUnit.VIDEO,
            )
        },
    )
    rules = CreatorRules(
        usage_rate_pct=Decimal("20.00"),
        usage_max_days=180,
        exclusivity_rate_pct=Decimal("30.00"),
        exclusivity_max_days=90,
        bundle_min_items=3,
        bundle_discount_pct=Decimal("0.00"),
        payment_terms_max_days=45,
        blocked_categories=(),
        approval_categories=(),
        approval_formats=("dedicated YouTube video", "launch under 7 days"),
    )
    terms = DealTerms(deliverables=(DeliverableRequest(DeliverableKind.YT_DEDICATED, 1),))

    policy = evaluate_policy(terms, card, rules)

    assert ApprovalReasonCode.APPROVAL_ITEM in policy.approval_reasons


def test_policy_requires_approval_for_launch_within_week(rate_card) -> None:
    from app.entities.deal import CreatorRules

    rules = CreatorRules(
        usage_rate_pct=Decimal("20.00"),
        usage_max_days=180,
        exclusivity_rate_pct=Decimal("30.00"),
        exclusivity_max_days=90,
        bundle_min_items=3,
        bundle_discount_pct=Decimal("0.00"),
        payment_terms_max_days=45,
        blocked_categories=(),
        approval_categories=(),
        approval_formats=("launch under 7 days",),
    )
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.YT_SHORT, 1),),
        launch_within_days=5,
    )

    policy = evaluate_policy(terms, rate_card, rules)

    assert ApprovalReasonCode.APPROVAL_ITEM in policy.approval_reasons


def test_policy_requires_approval_for_unlimited_usage(rate_card) -> None:
    from app.entities.deal import CreatorRules

    rules = CreatorRules(
        usage_rate_pct=Decimal("30.00"),
        usage_max_days=90,
        exclusivity_rate_pct=Decimal("25.00"),
        exclusivity_max_days=60,
        bundle_min_items=3,
        bundle_discount_pct=Decimal("10.00"),
        payment_terms_max_days=30,
        blocked_categories=(),
        approval_categories=(),
        approval_formats=(),
    )
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        usage_unlimited=True,
    )

    policy = evaluate_policy(terms, rate_card, rules)

    assert ApprovalReasonCode.USAGE_CAP in policy.approval_reasons
