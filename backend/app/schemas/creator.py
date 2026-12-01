from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.entities.enums import DeliverableKind, RateUnit
from app.types.money import Money


class CreatorSummary(BaseModel):
    id: UUID
    slug: str
    display_name: str
    vertical: str
    languages: list[str]
    currency: str


class ActiveDealRead(BaseModel):
    brand_name: str
    category: str
    exclusivity_scope: str
    starts_at: date
    ends_at: date
    notes: str | None


class CreatorDetail(CreatorSummary):
    timezone: str
    active_deals: list[ActiveDealRead]


class CreatorListResponse(BaseModel):
    items: list[CreatorSummary]


class RateCardItemRead(BaseModel):
    kind: str
    list_price: Money
    floor_price: Money
    unit: str


class RateCardRead(BaseModel):
    version: int
    effective_from: datetime
    is_current: bool
    items: list[RateCardItemRead]


class RulesRead(BaseModel):
    usage_rate_pct: float
    usage_max_days: int
    exclusivity_rate_pct: float
    exclusivity_max_days: int
    bundle_min_items: int
    bundle_discount_pct: float
    payment_terms_max_days: int
    blocked_categories: list[str]
    approval_categories: list[str]
    approval_formats: list[str]
    notes: str | None


class VoiceRead(BaseModel):
    tone: str
    style: str
    emoji_policy: str
    examples: list[str]
    updated_at: datetime


class VoiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tone: str | None = Field(default=None, min_length=1, max_length=200)
    style: str | None = Field(default=None, min_length=1, max_length=500)
    emoji_policy: str | None = Field(default=None, min_length=1, max_length=100)
    examples: list[str] | None = None


class RateCardItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: DeliverableKind
    list_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    floor_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    unit: RateUnit


class RulesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usage_rate_pct: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    usage_max_days: int = Field(ge=0)
    exclusivity_rate_pct: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    exclusivity_max_days: int = Field(ge=0)
    bundle_min_items: int = Field(ge=0)
    bundle_discount_pct: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    payment_terms_max_days: int = Field(ge=0)
    blocked_categories: list[str]
    approval_categories: list[str]
    approval_formats: list[str]
    notes: str | None = None


class RateCardUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RateCardItemUpdate] = Field(min_length=1)
    rules: RulesUpdate
