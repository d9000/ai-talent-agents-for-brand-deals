from decimal import Decimal
from typing import TypedDict
from uuid import UUID

from app.agent.llm_gateway import ModelMessage
from app.entities.agent import (
    ApprovalDecision,
    ApprovalSnapshot,
    CloseDecision,
    PolicyResult,
    Qualification,
    ToolResult,
)
from app.entities.conversation import ConversationContext
from app.entities.creator import CreatorContext
from app.entities.deal import DealSheetSnapshot, DealTerms, Quote
from app.entities.enums import Intent


class AgentState(TypedDict, total=False):
    conversation_id: UUID
    creator_id: UUID
    brand_id: UUID
    inbound_message_id: UUID
    inbound_body: str
    resume_decision: str | None

    intent: Intent
    qualification: Qualification
    missing_info: list[str]
    deal_terms: DealTerms | None
    quoted_total: Decimal | None

    deal_sheet: DealSheetSnapshot | None
    quote: Quote | None
    policy: PolicyResult | None
    approval: ApprovalSnapshot | None
    approval_decision: ApprovalDecision | None
    close_decision: CloseDecision | None

    creator_context: CreatorContext | None
    conversation_context: ConversationContext | None

    draft: str | None
    messages: list[ModelMessage]
    tool_results: list[ToolResult]

    provider: str
    model: str
    effort: str
    fallback_used: bool
    fallback_reason: str | None
    prompt_tokens: int
    cached_input_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal
    ttft_ms: int
    latency_ms: int
    error: str | None
    attempt: int
