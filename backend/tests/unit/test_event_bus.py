from uuid import uuid4

from app.lib.event_bus import ConversationEventBus


def test_event_bus_publishes_to_subscriber_and_replays_history() -> None:
    bus = ConversationEventBus()
    conversation_id = uuid4()
    queue, history = bus.subscribe(conversation_id)

    assert history == []
    bus.publish(conversation_id, {"event": "message.completed", "data": {"body": "hi"}})

    event = queue.get_nowait()
    assert event["id"] == 1
    assert event["event"] == "message.completed"
    assert event["data"] == {"body": "hi"}

    _, replay = bus.subscribe(conversation_id)
    assert len(replay) == 1
    assert replay[0]["id"] == 1


def test_event_bus_history_is_capped_at_fifty() -> None:
    bus = ConversationEventBus()
    conversation_id = uuid4()

    for index in range(55):
        bus.publish(conversation_id, {"event": "heartbeat", "data": {"index": index}})

    _, history = bus.subscribe(conversation_id)

    assert len(history) == 50
    assert history[0]["id"] == 6
    assert history[-1]["id"] == 55


def test_event_bus_unsubscribe_stops_delivery() -> None:
    bus = ConversationEventBus()
    conversation_id = uuid4()
    queue, _ = bus.subscribe(conversation_id)

    bus.unsubscribe(conversation_id, queue)
    bus.publish(conversation_id, {"event": "heartbeat", "data": {}})

    assert queue.empty()
