from app.entities.agent import PolicyResult
from app.entities.deal import CreatorRules, DealTerms, RateCard
from app.entities.enums import ApprovalReasonCode


def evaluate_policy(
    terms: DealTerms,
    rate_card: RateCard,
    rules: CreatorRules,
) -> PolicyResult:
    categories = {value.strip().lower() for value in terms.categories}
    formats = {value.strip().lower() for value in terms.formats}

    blocked_category = next(
        (value for value in categories if value in _normalized(rules.blocked_categories)),
        None,
    )
    if blocked_category is not None:
        return PolicyResult(
            blocked=True,
            blocked_reason=f"blocked category: {blocked_category}",
            approval_reasons=(),
            violations=(),
        )

    violations: list[str] = []
    approval_reasons: list[ApprovalReasonCode] = []

    if not terms.deliverables:
        violations.append("missing_deliverables")
    if terms.usage_days < 0 or terms.exclusivity_days < 0 or terms.payment_terms_days < 0:
        violations.append("negative_terms")

    for request in terms.deliverables:
        item = rate_card.items.get(request.kind)
        if item is None:
            violations.append(f"unknown_deliverable:{request.kind.value}")
            continue
        if request.quantity <= 0:
            violations.append(f"invalid_quantity:{request.kind.value}")
        unit_price = request.unit_price if request.unit_price is not None else item.list_price
        if unit_price < item.floor_price:
            approval_reasons.append(ApprovalReasonCode.BELOW_FLOOR)

    if terms.usage_days > rules.usage_max_days:
        approval_reasons.append(ApprovalReasonCode.USAGE_CAP)
    if terms.exclusivity_days > rules.exclusivity_max_days:
        approval_reasons.append(ApprovalReasonCode.EXCLUSIVITY_CAP)
    if terms.payment_terms_days > rules.payment_terms_max_days:
        approval_reasons.append(ApprovalReasonCode.PAYMENT_TERMS)
    if categories & _normalized(rules.approval_categories):
        approval_reasons.append(ApprovalReasonCode.APPROVAL_ITEM)
    if formats & _normalized(rules.approval_formats):
        approval_reasons.append(ApprovalReasonCode.APPROVAL_ITEM)

    return PolicyResult(
        blocked=False,
        blocked_reason=None,
        approval_reasons=tuple(dict.fromkeys(approval_reasons)),
        violations=tuple(violations),
    )


def _normalized(values: tuple[str, ...]) -> set[str]:
    return {value.strip().lower() for value in values}
