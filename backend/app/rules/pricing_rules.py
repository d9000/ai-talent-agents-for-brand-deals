from decimal import ROUND_HALF_UP, Decimal

from app.entities.deal import CreatorRules, DealTerms, Quote, QuoteLine, RateCard

MONEY_QUANTUM = Decimal("0.01")


def quote_deal(terms: DealTerms, rate_card: RateCard, rules: CreatorRules) -> Quote:
    if not terms.deliverables:
        raise ValueError("Deal terms must include at least one deliverable.")

    lines: list[QuoteLine] = []
    for request in terms.deliverables:
        if request.quantity <= 0:
            raise ValueError("Deliverable quantity must be positive.")
        item = rate_card.items.get(request.kind)
        if item is None:
            raise ValueError(f"Deliverable {request.kind.value} is not on the rate card.")
        unit_price = request.unit_price if request.unit_price is not None else item.list_price
        if unit_price < 0:
            raise ValueError("Unit price cannot be negative.")
        lines.append(
            QuoteLine(
                kind=request.kind,
                quantity=request.quantity,
                unit_price=_money(unit_price),
                list_price=item.list_price,
                floor_price=item.floor_price,
                line_total=_money(unit_price * request.quantity),
            )
        )

    subtotal = _money(sum((line.line_total for line in lines), Decimal("0")))
    deliverable_count = sum(item.quantity for item in terms.deliverables)
    discount = Decimal("0.00")
    if deliverable_count >= rules.bundle_min_items and rules.bundle_discount_pct > 0:
        discount = _money(subtotal * rules.bundle_discount_pct / Decimal("100"))

    discounted = subtotal - discount
    usage_fee = _money(
        discounted
        * rules.usage_rate_pct
        / Decimal("100")
        * Decimal(terms.usage_days)
        / Decimal("30")
    )
    exclusivity_fee = _money(
        discounted
        * rules.exclusivity_rate_pct
        / Decimal("100")
        * Decimal(terms.exclusivity_days)
        / Decimal("30")
    )
    total = _money(discounted + usage_fee + exclusivity_fee)

    return Quote(
        lines=tuple(lines),
        subtotal=subtotal,
        discount=discount,
        usage_fee=usage_fee,
        exclusivity_fee=exclusivity_fee,
        total=total,
        usage_days=terms.usage_days,
        exclusivity_days=terms.exclusivity_days,
        payment_terms_days=terms.payment_terms_days,
        rate_card_version=rate_card.version,
    )


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
