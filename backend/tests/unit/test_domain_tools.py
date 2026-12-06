from decimal import Decimal

from app.agent.tools import DOMAIN_TOOL_SPECS, check_policy, quote_terms
from app.entities.deal import DealTerms, DeliverableRequest
from app.entities.enums import DeliverableKind


def test_domain_tool_contracts_are_declared() -> None:
    assert {tool.name for tool in DOMAIN_TOOL_SPECS} == {
        "quote_deal",
        "check_policy",
        "check_close",
    }


def test_quote_and_policy_tools_share_deterministic_rules(rate_card, creator_context) -> None:
    terms = DealTerms(
        deliverables=(DeliverableRequest(DeliverableKind.REEL, 1),),
        usage_days=30,
    )

    quote = quote_terms(terms, rate_card, creator_context.rules)
    policy = check_policy(terms, rate_card, creator_context.rules)

    assert quote.total == Decimal("1560.00")
    assert policy.blocked is False
