from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.entities.deal import DealTerms
from app.entities.enums import (
    ApprovalDecisionType,
    ApprovalReasonCode,
    ApprovalStatus,
    Intent,
)


@dataclass(frozen=True, slots=True)
class Qualification:
    fit: bool
    blocked_category: str | None
    is_spam: bool
    missing_info: tuple[str, ...]
    attention_score: Decimal


@dataclass(frozen=True, slots=True)
class PolicyResult:
    blocked: bool
    blocked_reason: str | None
    approval_reasons: tuple[ApprovalReasonCode, ...]
    violations: tuple[str, ...]

    @property
    def within_rules(self) -> bool:
        return not self.blocked and not self.violations and not self.approval_reasons


@dataclass(frozen=True, slots=True)
class ApprovalSnapshot:
    reason_code: ApprovalReasonCode
    terms: DealTerms
    terms_hash: str
    status: ApprovalStatus
    recommendation: str
    approval_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    decision: ApprovalDecisionType
    free_text: str | None = None


@dataclass(frozen=True, slots=True)
class CloseDecision:
    allowed: bool
    reasons: tuple[str, ...]
    requires_approval: bool


@dataclass(frozen=True, slots=True)
class ToolResult:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True, slots=True)
class AgentOutcome:
    intent: Intent
    qualification: Qualification
    draft: str | None
    approval: ApprovalSnapshot | None
    close_decision: CloseDecision | None
