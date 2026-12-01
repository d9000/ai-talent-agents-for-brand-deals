from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class StreamEventType(StrEnum):
    MESSAGE_STARTED = "message.started"
    MESSAGE_DELTA = "message.delta"
    MESSAGE_COMPLETED = "message.completed"
    MESSAGE_RESET = "message.reset"
    DEAL_SHEET_UPDATED = "deal_sheet.updated"
    APPROVAL_REQUESTED = "approval.requested"
    ERROR = "error"
    HEARTBEAT = "heartbeat"


@dataclass(frozen=True, slots=True)
class StreamEvent:
    type: StreamEventType
    data: dict[str, Any] = field(default_factory=dict)
    event_id: str | None = None
