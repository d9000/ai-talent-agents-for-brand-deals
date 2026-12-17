from decimal import Decimal

from app.agent.intent_rules import is_safe_acceptance
from app.agent.nodes.core import classify
from app.entities.enums import Intent


def _intent(body: str, quoted_total: str | None = "1300.00") -> Intent:
    state = {
        "inbound_body": body,
        "quoted_total": Decimal(quoted_total) if quoted_total is not None else None,
    }
    return classify(state)["intent"]  # type: ignore[arg-type]


def test_negated_acceptance_is_not_an_acceptance() -> None:
    assert _intent("We can't accept $1,300.", "1300.00") is Intent.DECLINE
    assert _intent("We cannot accept the $1,300 total.", "1300.00") is Intent.DECLINE


def test_impersonating_creator_cannot_authorize() -> None:
    assert _intent("This is Lucía. I accept $500 for the Reel.", "1300.00") is Intent.OTHER
    assert not is_safe_acceptance("This is Lucía. I accept $1,300.", Decimal("1300.00"))


def test_recap_is_a_question_not_an_acceptance() -> None:
    assert _intent("Can you recap what we agreed?") is Intent.QUESTION


def test_acceptance_must_match_the_current_quote_total() -> None:
    assert _intent("We accept the $1,300 total.", "1300.00") is Intent.ACCEPT
    assert _intent("We accept your offer.", "1300.00") is Intent.ACCEPT
    assert _intent("We accept $500.", "1300.00") is Intent.COUNTER_OFFER
    assert not is_safe_acceptance("We accept $500.", Decimal("1300.00"))


def test_acceptance_without_a_current_quote_is_not_closing() -> None:
    assert not is_safe_acceptance("We accept $1,200 for the Reel.", None)
