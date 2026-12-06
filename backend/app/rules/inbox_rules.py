from decimal import ROUND_HALF_UP, Decimal

from app.entities.agent import Qualification
from app.entities.deal import DealTerms

MONEY = Decimal("0.01")


def score_inbox(
    qualification: Qualification | None,
    terms: DealTerms | None,
) -> Decimal:
    if qualification is None:
        return Decimal("0.00")
    if qualification.is_spam or qualification.blocked_category is not None:
        return Decimal("0.00")

    legitimacy = Decimal("40")
    category_fit = Decimal("25")
    budget = (
        Decimal("20")
        if terms is not None
        and (
            terms.offer_total is not None
            or any(item.unit_price is not None for item in terms.deliverables)
        )
        else Decimal("0")
    )
    completeness = Decimal("15") if terms is not None and terms.deliverables else Decimal("0")
    return (legitimacy + category_fit + budget + completeness).quantize(
        MONEY,
        rounding=ROUND_HALF_UP,
    )
