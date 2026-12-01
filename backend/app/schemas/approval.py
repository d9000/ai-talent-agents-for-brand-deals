from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.types.money import Money


class ApprovalRead(BaseModel):
    id: UUID
    conversation_id: UUID
    brand_name: str
    reason_code: str
    proposed_terms: dict[str, Any]
    terms_hash: str
    status: str
    agent_recommendation: str
    created_at: datetime
    resolved_at: datetime | None


class ApprovalListResponse(BaseModel):
    items: list[ApprovalRead]
    next_cursor: str | None


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject", "instruct"]
    free_text: str | None = None


class ApprovalDecisionResponse(BaseModel):
    approval: ApprovalRead
    conversation_status: str


class AgreementRead(BaseModel):
    id: UUID
    conversation_id: UUID
    brand_name: str
    version: int
    terms: dict[str, Any]
    terms_hash: str
    total: Money
    currency: str
    first_offer_total: Money
    uplift_ratio: float
    status: str
    created_at: datetime


class AgreementListResponse(BaseModel):
    items: list[AgreementRead]
    next_cursor: str | None
