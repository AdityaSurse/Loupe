"""Lightweight async publish/subscribe event bus for Loupe modules."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from loupe.log import get_logger

logger = get_logger(__name__)


class EventType(StrEnum):
    """Core event types emitted across Loupe subsystems."""

    WAKE = "wake"
    STATE_CHANGE = "state_change"
    MODE_CHANGE = "mode_change"
    MIC_LEVEL = "mic_level"
    SPEECH_START = "speech_start"
    SPEECH_END = "speech_end"
    PARTIAL_TRANSCRIPT = "partial_transcript"
    TRANSCRIPT = "transcript"
    THINKING = "thinking"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    CONFIRM_REQUEST = "confirm_request"
    FILE_CREATED = "file_created"
    REPLY = "reply"
    SPEAK = "speak"
    BARGE_IN = "barge_in"
    CANCEL = "cancel"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Event:
    """Immutable message dispatched through the event bus."""

    type: EventType
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "loupe"
    timestamp: float = field(default_factory=time.time)


EventHandler = Callable[[Event], Awaitable[None]]


class EventBus:
    """Async in-process event bus connecting ears, mouth, brain, tools, eyes, and UI."""

    def __init__(self) -> None:
        self._subscribers: dict[EventType, list[EventHandler]] = defaultdict(list)
        self._wildcard_subscribers: list[EventHandler] = []

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Register an async handler for a specific event type."""
        handlers = self._subscribers[event_type]
        if handler not in handlers:
            handlers.append(handler)

    def subscribe_all(self, handler: EventHandler) -> None:
        """Register an async handler that receives every published event."""
        if handler not in self._wildcard_subscribers:
            self._wildcard_subscribers.append(handler)

    def unsubscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Remove a previously registered handler for an event type."""
        handlers = self._subscribers.get(event_type)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def unsubscribe_all(self, handler: EventHandler) -> None:
        """Remove a previously registered wildcard handler."""
        if handler in self._wildcard_subscribers:
            self._wildcard_subscribers.remove(handler)

    async def publish(self, event: Event) -> None:
        """Dispatch an event concurrently to all matching subscribers."""
        handlers = [*self._subscribers.get(event.type, ()), *self._wildcard_subscribers]
        if not handlers:
            return

        results = await asyncio.gather(
            *(handler(event) for handler in handlers),
            return_exceptions=True,
        )
        for handler, result in zip(handlers, results, strict=True):
            if isinstance(result, BaseException):
                logger.error(
                    "Event handler %r failed for %s: %s",
                    handler,
                    event.type,
                    result,
                    exc_info=result,
                )

    async def emit(
        self,
        event_type: EventType,
        *,
        source: str = "loupe",
        **payload: Any,
    ) -> Event:
        """Build and publish an event in one call."""
        event = Event(type=event_type, payload=payload, source=source)
        await self.publish(event)
        return event


bus = EventBus()
