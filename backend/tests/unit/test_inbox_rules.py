from decimal import Decimal

from app.entities.agent import Qualification
from app.entities.deal import DealTerms, DeliverableRequest
from app.entities.enums import DeliverableKind
from app.rules.inbox_rules import score_inbox


def _qualification(**overrides: object) -> Qualification:
    values = {
        "fit": True,
        "blocked_category": None,
        "is_spam": False,
        "missing_info": (),
        "attention_score": Decimal("90.00"),
    }
    values.update(overrides)
    return Qualification(**values)


def test_complete_offer_scores_above_vague_message() -> None:
    complete = score_inbox(
        _qualification(),
        DealTerms(
            deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
            offer_total=Decimal("800.00"),
            usage_days=30,
        ),
    )
    vague = score_inbox(_qualification(fit=False, missing_info=("deliverables",)), None)

    assert complete > vague
    assert complete == Decimal("100.00")


def test_spam_and_blocked_offers_score_zero() -> None:
    assert score_inbox(_qualification(is_spam=True), None) == Decimal("0.00")
    assert score_inbox(
        _qualification(blocked_category="blocked category: betting"), None
    ) == Decimal("0.00")
