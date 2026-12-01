from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.entities.deal import CreatorRules, RateCard


@dataclass(frozen=True, slots=True)
class CreatorVoice:
    tone: str
    style: str
    emoji_policy: str
    examples: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ActiveDealContext:
    brand_name: str
    category: str
    exclusivity_scope: str
    ends_at: date


@dataclass(frozen=True, slots=True)
class CreatorContext:
    creator_id: UUID
    display_name: str
    currency: str
    rate_card: RateCard
    rules: CreatorRules
    voice: CreatorVoice
    active_deals: tuple[ActiveDealContext, ...]
