from app.agent.llm_gateway import ToolSpec
from app.entities.agent import ApprovalSnapshot, CloseDecision, PolicyResult
from app.entities.creator import ActiveDealContext
from app.entities.deal import CreatorRules, DealTerms, Quote, RateCard
from app.rules.close_rules import evaluate_close
from app.rules.escalation_rules import evaluate_policy
from app.rules.pricing_rules import quote_deal

DOMAIN_TOOL_SPECS = (
    ToolSpec(
        name="quote_deal",
        description="Compute the creator's quote from a rate card and deal terms.",
        parameters={
            "type": "object",
            "required": ["terms", "rate_card", "rules"],
            "properties": {},
        },
    ),
    ToolSpec(
        name="check_policy",
        description="Check whether terms are within the creator's rules or need approval.",
        parameters={
            "type": "object",
            "required": ["terms", "rate_card", "rules"],
            "properties": {},
        },
    ),
    ToolSpec(
        name="check_close",
        description="Apply the deterministic close gate and approval hash check.",
        parameters={
            "type": "object",
            "required": ["terms", "rate_card", "rules", "approval"],
            "properties": {},
        },
    ),
)


def quote_terms(terms: DealTerms, rate_card: RateCard, rules: CreatorRules) -> Quote:
    return quote_deal(terms, rate_card, rules)


def check_policy(
    terms: DealTerms,
    rate_card: RateCard,
    rules: CreatorRules,
    active_deals: tuple[ActiveDealContext, ...] = (),
) -> PolicyResult:
    return evaluate_policy(terms, rate_card, rules, active_deals)


def check_close(
    terms: DealTerms,
    rate_card: RateCard,
    rules: CreatorRules,
    approval: ApprovalSnapshot | None,
    active_deals: tuple[ActiveDealContext, ...] = (),
) -> CloseDecision:
    return evaluate_close(terms, rate_card, rules, approval, active_deals)
