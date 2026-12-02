from decimal import Decimal

from app.entities.agent import PolicyResult, Qualification
from app.entities.deal import DealTerms, DeliverableRequest
from app.entities.enums import ApprovalReasonCode, DeliverableKind, Intent


def test_deal_terms_has_deliverables() -> None:
    assert DealTerms(deliverables=()).has_deliverables is False
    assert (
        DealTerms(deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),)).has_deliverables
        is True
    )


def test_policy_result_within_rules_requires_no_exceptions() -> None:
    clean = PolicyResult(
        blocked=False,
        blocked_reason=None,
        approval_reasons=(),
        violations=(),
    )
    approval = PolicyResult(
        blocked=False,
        blocked_reason=None,
        approval_reasons=(ApprovalReasonCode.BELOW_FLOOR,),
        violations=(),
    )
    blocked = PolicyResult(
        blocked=True,
        blocked_reason="blocked category: betting",
        approval_reasons=(),
        violations=(),
    )

    assert clean.within_rules is True
    assert approval.within_rules is False
    assert blocked.within_rules is False


def test_qualification_and_intent_values() -> None:
    qualification = Qualification(
        fit=True,
        blocked_category=None,
        is_spam=False,
        missing_info=(),
        attention_score=Decimal("90.00"),
    )

    assert qualification.fit is True
    assert qualification.attention_score == Decimal("90.00")
    assert Intent.COUNTER_OFFER.value == "counter_offer"
