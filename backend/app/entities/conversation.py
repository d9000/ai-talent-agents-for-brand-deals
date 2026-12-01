from dataclasses import dataclass
from uuid import UUID

from app.entities.agent import ApprovalSnapshot
from app.entities.deal import DealSheetSnapshot


@dataclass(frozen=True, slots=True)
class ConversationContext:
    conversation_id: UUID
    brand_name: str
    recent_messages: tuple[str, ...] = ()
    has_previous_offer: bool = False
    deal_sheet: DealSheetSnapshot | None = None
    pending_approval: ApprovalSnapshot | None = None
