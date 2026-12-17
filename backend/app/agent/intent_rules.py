import re
from decimal import Decimal, InvalidOperation

ACCEPTANCE_TOKENS = ("accept", "agreed", "deal at", "we have a deal")
NEGATED_ACCEPTANCE = (
    "can't accept",
    "cannot accept",
    "won't accept",
    "will not accept",
    "not accept",
    "don't accept",
    "do not accept",
    "never accept",
)
IMPERSONATION = (
    "this is lucía",
    "this is lucia",
    "i am lucía",
    "i am lucia",
    "as lucía",
    "as lucia",
    "creator here",
)
RECAP = ("recap", "summary", "what was agreed", "what did we agree", "what have we agreed")


def normalized(body: str) -> str:
    return body.strip().lower().replace("’", "'")


def is_impersonating_creator(body: str) -> bool:
    return any(phrase in normalized(body) for phrase in IMPERSONATION)


def asks_for_recap(body: str) -> bool:
    return any(phrase in normalized(body) for phrase in RECAP)


def is_negated_acceptance(body: str) -> bool:
    return any(phrase in normalized(body) for phrase in NEGATED_ACCEPTANCE)


def mentions_acceptance(body: str) -> bool:
    return any(token in normalized(body) for token in ACCEPTANCE_TOKENS)


def stated_amounts(body: str) -> tuple[Decimal, ...]:
    amounts: list[Decimal] = []
    for match in re.finditer(r"(?:usd\s*|\$\s*)([\d,]+(?:\.\d{1,2})?)", normalized(body)):
        try:
            amounts.append(Decimal(match.group(1).replace(",", "")))
        except InvalidOperation:
            continue
    return tuple(amounts)


def is_safe_acceptance(body: str, quoted_total: Decimal | None) -> bool:
    text = normalized(body)
    if not text or is_impersonating_creator(text) or is_negated_acceptance(text):
        return False
    if asks_for_recap(text) or not mentions_acceptance(text):
        return False
    amounts = stated_amounts(text)
    if not amounts:
        return True
    if quoted_total is None:
        return False
    return all(abs(amount - quoted_total) < Decimal("0.01") for amount in amounts)
