from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.types.money import Money


class BrandRead(BaseModel):
    id: UUID
    name: str


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    creator_id: UUID
    brand_name: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=4000)
    client_message_id: str | None = Field(default=None, max_length=200)


class ConversationCreated(BaseModel):
    conversation_id: UUID
    status: str
    creator_id: UUID
    brand: BrandRead
    events_url: str


class ConversationSummary(BaseModel):
    conversation_id: UUID
    brand_name: str
    status: str
    current_offer: Money | None
    currency: str
    priority_score: float
    needs_attention: bool
    last_message_at: datetime | None
    last_message_preview: str | None = None
    last_message_author: str | None = None


class ConversationListResponse(BaseModel):
    items: list[ConversationSummary]
    next_cursor: str | None


class DealSheetSummary(BaseModel):
    version: int
    status: str
    total: Money


class ConversationDetail(BaseModel):
    conversation_id: UUID
    creator_id: UUID
    brand: BrandRead
    status: str
    current_offer: Money | None
    currency: str
    priority_score: float
    needs_attention: bool
    filtered_reason: str | None
    last_message_at: datetime | None
    deal_sheet: DealSheetSummary | None


class MessageRead(BaseModel):
    id: UUID
    author: str
    body: str
    provider: str | None
    model: str | None
    fallback_used: bool
    created_at: datetime


class MessageListResponse(BaseModel):
    items: list[MessageRead]
    next_cursor: str | None


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=4000)
    client_message_id: str | None = Field(default=None, max_length=200)


class MessageQueued(BaseModel):
    message_id: UUID
    agent_run_id: UUID
    status: str


class DealLineRead(BaseModel):
    kind: str
    quantity: int
    list_price: Money
    floor_price: Money | None
    discount: Money
    line_total: Money
    position: int


class DealSheetVersionRead(BaseModel):
    version: int
    status: str
    terms: dict[str, Any]
    subtotal: Money
    discount: Money
    usage_fee: Money
    exclusivity_fee: Money
    total: Money
    usage_days: int
    exclusivity_days: int
    currency: str
    rate_card_version: int
    created_by: str
    created_at: datetime


class DealSheetRead(BaseModel):
    conversation_id: UUID
    current_version: int
    status: str
    updated_at: datetime
    current: DealSheetVersionRead
    lines: list[DealLineRead]
    history: list[DealSheetVersionRead]
