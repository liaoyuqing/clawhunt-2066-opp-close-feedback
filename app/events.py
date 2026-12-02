"""In-process event bus for the opportunity lifecycle.

The ticket requires an opportunity.closed event to be published and requires
two subscribers to be triggered by it.  The bus is deliberately synchronous:
the API response is only sent after every subscriber has run, so the test
suite can assert on counters without sleeping.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


@dataclass(frozen=True)
class Event:
    """A published domain event."""

    name: str
    payload: dict[str, Any] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class EventBus:
    """A tiny synchronous publish and subscribe hub."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[Event], None]]] = {}
        self._published: list[Event] = []

    def subscribe(self, name: str, handler: Callable[[Event], None]) -> None:
        """Register a handler for the given event name."""
        self._subscribers.setdefault(name, []).append(handler)

    def subscribers(self, name: str) -> list[Callable[[Event], None]]:
        """Return the handlers registered for the event name."""
        return list(self._subscribers.get(name, []))

    def subscriber_count(self, name: str) -> int:
        """Return the number of handlers registered for the event name."""
        return len(self._subscribers.get(name, []))

    def published(self, name: str | None = None) -> list[Event]:
        """Return the events published so far, optionally filtered by name."""
        if name is None:
            return list(self._published)
        return [event for event in self._published if event.name == name]

    def publish(self, name: str, payload: dict[str, Any] | None = None) -> Event:
        """Publish an event and call every subscriber synchronously."""
        event = Event(name=name, payload=dict(payload or {}))
        self._published.append(event)
        for handler in list(self._subscribers.get(name, [])):
            handler(event)
        return event


bus = EventBus()

OPPORTUNITY_CLOSED = "opportunity.closed"
