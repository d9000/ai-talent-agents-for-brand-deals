import asyncio
from typing import Any
from uuid import UUID


class ConversationEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[UUID, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._history: dict[UUID, list[dict[str, Any]]] = {}
        self._next_id: dict[UUID, int] = {}

    def subscribe(
        self,
        conversation_id: UUID,
    ) -> tuple[asyncio.Queue[dict[str, Any]], list[dict[str, Any]]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.setdefault(conversation_id, set()).add(queue)
        return queue, list(self._history.get(conversation_id, ()))

    def unsubscribe(
        self,
        conversation_id: UUID,
        queue: asyncio.Queue[dict[str, Any]],
    ) -> None:
        subscribers = self._subscribers.get(conversation_id)
        if subscribers is None:
            return
        subscribers.discard(queue)
        if not subscribers:
            self._subscribers.pop(conversation_id, None)

    def publish(
        self,
        conversation_id: UUID,
        event: dict[str, Any],
        *,
        store: bool = True,
    ) -> None:
        sequence = self._next_id.get(conversation_id, 0) + 1
        self._next_id[conversation_id] = sequence
        stored = {**event, "id": sequence}
        if store:
            history = self._history.setdefault(conversation_id, [])
            history.append(stored)
            if len(history) > 50:
                del history[: len(history) - 50]
        for queue in list(self._subscribers.get(conversation_id, ())):
            queue.put_nowait(stored)


event_bus = ConversationEventBus()
