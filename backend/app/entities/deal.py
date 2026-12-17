from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from app.entities.enums import DeliverableKind, RateUnit


@dataclass(frozen=True, slots=True)
class DeliverableRequest:
    kind: DeliverableKind
    quantity: int
    unit_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class DealTerms:
    deliverables: tuple[DeliverableRequest, ...]
    usage_days: int = 0
    exclusivity_days: int = 0
    payment_terms_days: int = 30
    categories: tuple[str, ...] = ()
    formats: tuple[str, ...] = ()
    offer_total: Decimal | None = None
    launch_within_days: int | None = None
    usage_unlimited: bool = False
    talking_points: tuple[str, ...] = ()

    @property
    def has_deliverables(self) -> bool:
        return bool(self.deliverables)


@dataclass(frozen=True, slots=True)
class RateCardItem:
    kind: DeliverableKind
    list_price: Decimal
    floor_price: Decimal
    unit: RateUnit


@dataclass(frozen=True, slots=True)
class RateCard:
    version: int
    items: Mapping[DeliverableKind, RateCardItem]


@dataclass(frozen=True, slots=True)
class CreatorRules:
    usage_rate_pct: Decimal
    usage_max_days: int
    exclusivity_rate_pct: Decimal
    exclusivity_max_days: int
    bundle_min_items: int
    bundle_discount_pct: Decimal
    payment_terms_max_days: int
    blocked_categories: tuple[str, ...]
    approval_categories: tuple[str, ...]
    approval_formats: tuple[str, ...]
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class QuoteLine:
    kind: DeliverableKind
    quantity: int
    unit_price: Decimal
    list_price: Decimal
    floor_price: Decimal
    line_total: Decimal


@dataclass(frozen=True, slots=True)
class Quote:
    lines: tuple[QuoteLine, ...]
    subtotal: Decimal
    discount: Decimal
    usage_fee: Decimal
    exclusivity_fee: Decimal
    total: Decimal
    usage_days: int
    exclusivity_days: int
    payment_terms_days: int
    rate_card_version: int


@dataclass(frozen=True, slots=True)
class DealSheetSnapshot:
    conversation_id: UUID
    version: int
    status: str
    terms: DealTerms
    quote: Quote
    updated_at: datetime
