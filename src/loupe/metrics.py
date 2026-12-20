"""Latency tracker measuring end-of-speech to first spoken word (goal < 2.0 s)."""

from __future__ import annotations

import time
from collections.abc import Callable

from loupe.events import Event, EventBus, EventType

DEFAULT_LATENCY_GOAL_S: float = 2.0


class LatencyTracker:
    """Records ``speech_end -> first speak`` latency and reports goal attainment."""

    def __init__(
        self,
        *,
        goal_s: float = DEFAULT_LATENCY_GOAL_S,
        clock: Callable[[], float] = time.monotonic,
        on_sample: Callable[[float, bool], None] | None = None,
    ) -> None:
        self.goal_s = goal_s
        self._clock = clock
        self._on_sample = on_sample
        self._speech_end_at: float | None = None
        self.samples: list[float] = []

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(EventType.SPEECH_END, self._on_speech_end)
        bus.subscribe(EventType.SPEAK, self._on_speak)

    def detach(self, bus: EventBus) -> None:
        bus.unsubscribe(EventType.SPEECH_END, self._on_speech_end)
        bus.unsubscribe(EventType.SPEAK, self._on_speak)

    async def _on_speech_end(self, _event: Event) -> None:
        self.mark_speech_end()

    async def _on_speak(self, _event: Event) -> None:
        self.mark_first_spoken_word()

    def mark_speech_end(self) -> None:
        """Start the timer when the user finishes speaking."""
        self._speech_end_at = self._clock()

    def mark_first_spoken_word(self) -> float | None:
        """Stop the timer when Loupe starts speaking its first sentence."""
        if self._speech_end_at is None:
            return None
        elapsed = max(0.0, self._clock() - self._speech_end_at)
        self._speech_end_at = None
        self.samples.append(elapsed)
        met_goal = elapsed < self.goal_s
        if self._on_sample is not None:
            self._on_sample(elapsed, met_goal)
        return elapsed

    @property
    def last_s(self) -> float | None:
        return self.samples[-1] if self.samples else None

    @property
    def average_s(self) -> float | None:
        if not self.samples:
            return None
        return sum(self.samples) / len(self.samples)

    def format_last(self) -> str:
        """Return a concise printable latency summary for the most recent turn."""
        if self.last_s is None:
            return "no latency samples yet"
        status = "OK" if self.last_s < self.goal_s else "SLOW"
        return f"latency: {self.last_s:.2f}s (goal < {self.goal_s:.1f}s) [{status}]"
