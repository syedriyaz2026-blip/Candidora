import asyncio

from backend.events import DomainEvent, EventBus


def test_repeated_subscription_delivers_event_once(monkeypatch):
    bus = EventBus()
    received = []

    async def persist(event):
        pass

    async def receive(event):
        received.append(event.event_id)

    monkeypatch.setattr(bus, "_persist_event", persist)
    bus.subscribe("*", receive)
    bus.subscribe("*", receive)
    event = DomainEvent("test.updated", "item", "test", {})
    asyncio.run(bus.publish(event))
    assert received == [event.event_id]


def test_subscriber_can_unsubscribe_without_skipping_other_listeners(monkeypatch):
    bus = EventBus()
    received = []

    async def persist(event):
        pass

    async def once(event):
        received.append("once")
        bus.unsubscribe("test.updated", once)

    async def always(event):
        received.append("always")

    monkeypatch.setattr(bus, "_persist_event", persist)
    bus.subscribe("test.updated", once)
    bus.subscribe("test.updated", always)
    event = DomainEvent("test.updated", "item", "test", {})
    asyncio.run(bus.publish(event))
    asyncio.run(bus.publish(event))
    bus.unsubscribe("missing", once)
    assert received == ["once", "always", "always"]
