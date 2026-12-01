import json
from typing import Protocol

from app.types.events import StreamEvent


class EventPublisher(Protocol):
    def publish(self, event: StreamEvent) -> None: ...


class InMemoryEventPublisher:
    def __init__(self) -> None:
        self.events: list[StreamEvent] = []

    def publish(self, event: StreamEvent) -> None:
        self.events.append(event)


def encode_sse(event: StreamEvent) -> str:
    lines: list[str] = []
    if event.event_id is not None:
        lines.append(f"id: {event.event_id}")
    lines.append(f"event: {event.type.value}")
    payload = json.dumps(
        event.data,
        default=str,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    for line in payload.splitlines() or [""]:
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"
