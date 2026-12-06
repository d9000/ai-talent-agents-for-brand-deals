from app.entities.agent import ApprovalSnapshot, CloseDecision
from app.entities.creator import ActiveDealContext
from app.entities.deal import CreatorRules, DealTerms, RateCard
from app.entities.enums import ApprovalStatus
from app.rules.escalation_rules import evaluate_policy
from app.rules.terms_rules import terms_hash


def evaluate_close(
    terms: DealTerms,
    rate_card: RateCard,
    rules: CreatorRules,
    approval: ApprovalSnapshot | None,
    active_deals: tuple[ActiveDealContext, ...] = (),
) -> CloseDecision:
    policy = evaluate_policy(terms, rate_card, rules, active_deals)
    if policy.blocked:
        return CloseDecision(
            allowed=False,
            reasons=(policy.blocked_reason or "blocked",),
            requires_approval=False,
        )
    if policy.violations:
        return CloseDecision(
            allowed=False,
            reasons=policy.violations,
            requires_approval=False,
        )
    if not policy.approval_reasons:
        return CloseDecision(allowed=True, reasons=(), requires_approval=False)

    if approval is None:
        return CloseDecision(
            allowed=False,
            reasons=tuple(reason.value for reason in policy.approval_reasons),
            requires_approval=True,
        )
    if approval.status != ApprovalStatus.APPROVED:
        return CloseDecision(
            allowed=False,
            reasons=("approval_not_approved",),
            requires_approval=True,
        )
    if approval.terms_hash != terms_hash(terms):
        return CloseDecision(
            allowed=False,
            reasons=("approval_stale_terms",),
            requires_approval=True,
        )
    return CloseDecision(allowed=True, reasons=(), requires_approval=True)
