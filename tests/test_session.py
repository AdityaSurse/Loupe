"""Tests for wake-word detection and the conversation state machine."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from loupe.ears import (
    DEFAULT_WAKE_MODEL,
    FRAME_SAMPLES,
    WAKE_CHUNK_SAMPLES,
    WakeWordDetector,
)
from loupe.events import Event, EventBus, EventType
from loupe.session import Session, SessionState, is_cancel_phrase


class _FakeWakePredictor:
    def __init__(self, scores: list[dict[str, float]]) -> None:
        self._scores = list(scores)
        self.received_chunks: list[np.ndarray] = []
        self.reset_calls = 0

    def predict(self, pcm_int16: np.ndarray) -> dict[str, float]:
        self.received_chunks.append(pcm_int16)
        if not self._scores:
            return {DEFAULT_WAKE_MODEL: 0.0}
        return self._scores.pop(0)

    def reset(self) -> None:
        self.reset_calls += 1


def test_is_cancel_phrase() -> None:
    for phrase in ("stop", "Stop.", "cancel", "CANCEL!", "never mind", "nevermind", "Loupe, stop"):
        assert is_cancel_phrase(phrase), f"Expected cancel phrase: {phrase!r}"

    for command in ("stop the docker container", "cancel my 3pm meeting? no", "open README.md"):
        assert not is_cancel_phrase(command), f"Should not cancel: {command!r}"


async def test_wake_word_default_model_custom_path_and_event() -> None:
    bus = EventBus()
    wakes: list[Event] = []

    async def on_wake(event: Event) -> None:
        wakes.append(event)

    bus.subscribe(EventType.WAKE, on_wake)

    predictor = _FakeWakePredictor(
        [
            {"hey_jarvis": 0.1},
            {"hey_jarvis": 0.85},
            {"hey_jarvis": 0.90},  # suppressed by cooldown
        ]
    )
    wake = WakeWordDetector(
        model_name=DEFAULT_WAKE_MODEL,
        threshold=0.5,
        cooldown_s=1.0,
        bus=bus,
        predictor=predictor,
    )
    assert wake.label == "hey_jarvis"

    custom = WakeWordDetector(model_path="models/hey_loupe.onnx", bus=bus, predictor=predictor)
    assert custom.label == "hey_loupe"

    # Feed 9 * 480 = 4320 samples -> 3 full 1280-sample chunks.
    frame = np.full(FRAME_SAMPLES, 0.25, dtype=np.float32)
    hits = [await wake.process_frame(frame) for _ in range(9)]

    assert sum(hits) == 1
    assert len(predictor.received_chunks) == 3
    assert predictor.received_chunks[0].shape == (WAKE_CHUNK_SAMPLES,)
    assert predictor.received_chunks[0].dtype == np.int16
    assert len(wakes) == 1
    assert wakes[0].type == EventType.WAKE
    assert wakes[0].payload["model"] == "hey_jarvis"


async def test_session_full_cycle_chime_and_follow_up_timeout() -> None:
    bus = EventBus()
    transitions: list[tuple[str, str]] = []
    chimes = 0

    async def on_state(event: Event) -> None:
        transitions.append((str(event.payload["from"]), str(event.payload["to"])))

    def chime() -> None:
        nonlocal chimes
        chimes += 1

    async def reply(_text: str) -> str:
        return "Tests passed."

    async def speak(_text: str) -> None:
        await asyncio.sleep(0)

    bus.subscribe(EventType.STATE_CHANGE, on_state)
    session = Session(
        bus=bus,
        follow_up_s=0.05,
        chime=chime,
        on_transcript=reply,
        on_speak=speak,
    )
    session.attach()
    try:
        assert session.state == SessionState.IDLE

        await bus.emit(EventType.WAKE, source="test", model="hey_jarvis")
        assert session.state == SessionState.LISTENING
        assert chimes == 1

        await bus.emit(EventType.TRANSCRIPT, source="test", text="run the tests")
        await asyncio.sleep(0.02)
        assert session.state == SessionState.LISTENING
        assert session.follow_up_active

        # Wait for the follow-up window to expire -> returns to IDLE.
        await asyncio.sleep(0.08)
        assert session.state == SessionState.IDLE
    finally:
        session.detach()

    assert transitions == [
        ("idle", "listening"),
        ("listening", "thinking"),
        ("thinking", "speaking"),
        ("speaking", "listening"),
        ("listening", "idle"),
    ]


async def test_session_speech_start_cancels_follow_up_timer() -> None:
    bus = EventBus()
    session = Session(bus=bus, follow_up_s=0.05, chime=lambda: None)
    session.attach()
    try:
        await bus.emit(EventType.WAKE, source="test", model="hey_jarvis")
        await session.transition(SessionState.THINKING, reason="test")
        await session.start_speaking("Done.")
        await session.finish_speaking()
        assert session.follow_up_active

        await bus.emit(EventType.SPEECH_START, source="test")
        assert not session.follow_up_active

        await asyncio.sleep(0.08)
        assert session.state == SessionState.LISTENING
    finally:
        session.detach()


@pytest.mark.parametrize("phrase", ["stop", "cancel", "never mind"])
@pytest.mark.parametrize(
    "state",
    [SessionState.LISTENING, SessionState.THINKING, SessionState.SPEAKING],
)
async def test_spoken_cancel_returns_to_idle_from_any_active_state(
    phrase: str,
    state: SessionState,
) -> None:
    bus = EventBus()
    cancels: list[Event] = []

    async def on_cancel(event: Event) -> None:
        cancels.append(event)

    bus.subscribe(EventType.CANCEL, on_cancel)
    session = Session(bus=bus, follow_up_s=8.0, chime=lambda: None)
    session.attach()
    try:
        await session.transition(state, reason="setup")
        await bus.emit(EventType.TRANSCRIPT, source="test", text=phrase)
        assert session.state == SessionState.IDLE
        assert len(cancels) == 1
    finally:
        session.detach()
