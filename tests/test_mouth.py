"""Tests for loupe.mouth (TTS backends, sanitization, streaming, barge-in, echo brain)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import patch

import pytest

from loupe.events import Event, EventBus, EventType
from loupe.mouth import (
    CODE_SCREEN_PHRASE,
    MacSayBackend,
    PiperTTSBackend,
    Speaker,
    create_tts_backend,
    iter_sentences,
    sanitize_for_speech,
)
from loupe.session import Session, SessionState, echo_brain


class _FakeTTSBackend:
    name = "fake-tts"

    def __init__(self, *, delay_s: float = 0.0) -> None:
        self.delay_s = delay_s
        self.spoken: list[str] = []
        self.stop_calls = 0

    def is_available(self) -> bool:
        return True

    async def speak(self, text: str, stop_event: asyncio.Event) -> bool:
        self.spoken.append(text)
        if self.delay_s <= 0:
            return not stop_event.is_set()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=self.delay_s)
            return False
        except TimeoutError:
            return True

    def stop(self) -> None:
        self.stop_calls += 1


async def _chunks(items: list[str]) -> AsyncIterator[str]:
    for item in items:
        yield item


def test_sanitize_for_speech_hides_code_blocks_and_long_paths() -> None:
    text = (
        "Here is the fix:\n```python\ndef foo():\n    return 42\n```\n"
        "Saved to /Users/aditya/Documents/loupe/src/loupe/ears/stt.py."
    )
    sanitized = sanitize_for_speech(text)
    assert "def foo" not in sanitized
    assert "/Users/aditya" not in sanitized
    assert CODE_SCREEN_PHRASE in sanitized
    assert sanitized.count(CODE_SCREEN_PHRASE) == 2

    # Truly adjacent code blocks / long paths collapse into a single phrase.
    adjacent = "```py\nx=1\n```\n/Users/aditya/Documents/loupe/src/loupe/ears/stt.py"
    assert sanitize_for_speech(adjacent) == CODE_SCREEN_PHRASE


def test_sanitize_for_speech_preserves_normal_text_and_short_names() -> None:
    assert sanitize_for_speech("I updated **README.md** and `config.py`.") == (
        "I updated README.md and config.py."
    )


async def test_iter_sentences_streams_early_and_masks_split_code_fence() -> None:
    parts = [
        "First sentence. Second ",
        "sentence with v3.11 and e.g. examples! ",
        "```python\nprint('secret')\n",
        "return True\n```\n",
        "All done",
    ]
    sentences = [s async for s in iter_sentences(_chunks(parts))]
    assert sentences == [
        "First sentence.",
        "Second sentence with v3.11 and e.g. examples!",
        CODE_SCREEN_PHRASE,
        "All done",
    ]


async def test_speaker_yields_first_sentence_before_stream_finishes() -> None:
    backend = _FakeTTSBackend()
    speaker = Speaker(backend=backend, bus=None)
    gate = asyncio.Event()

    async def stream() -> AsyncIterator[str]:
        yield "Hello there. "
        await gate.wait()
        yield "Second line."

    task = asyncio.create_task(speaker.speak_stream(stream()))
    await asyncio.sleep(0.02)
    assert backend.spoken == ["Hello there."]
    gate.set()
    assert await task is True
    assert backend.spoken == ["Hello there.", "Second line."]


def test_create_tts_backend_selects_piper_or_falls_back_to_say(tmp_path: Path) -> None:
    with patch("loupe.mouth.tts.importlib.util.find_spec", return_value=object()):
        # Missing model -> falls back to macOS say.
        fallback = create_tts_backend(voice="en_US-lessac-medium", models_dir=tmp_path)
        assert isinstance(fallback, MacSayBackend)

        # Present .onnx model -> picks Piper.
        (tmp_path / "en_US-lessac-medium.onnx").write_bytes(b"fake")
        chosen = create_tts_backend(voice="en_US-lessac-medium", models_dir=tmp_path)
        assert isinstance(chosen, PiperTTSBackend)

    with pytest.raises(ValueError, match="Unknown TTS backend"):
        create_tts_backend(backend="invalid")


async def test_speaker_barge_in_stops_audio_and_switches_to_listening() -> None:
    bus = EventBus()
    barge_ins: list[Event] = []

    async def on_barge(event: Event) -> None:
        barge_ins.append(event)

    bus.subscribe(EventType.BARGE_IN, on_barge)
    backend = _FakeTTSBackend(delay_s=5.0)
    speaker = Speaker(backend=backend, bus=bus)

    session = Session(
        bus=bus,
        follow_up_s=8.0,
        chime=lambda: None,
        on_transcript=echo_brain,
        on_speak=speaker.speak,
        on_stop_speaking=speaker.stop,
    )
    session.attach()
    try:
        await bus.emit(EventType.WAKE, source="test", model="hey_jarvis")
        await bus.emit(EventType.TRANSCRIPT, source="test", text="tell me a long story")
        await asyncio.sleep(0.03)
        assert session.state == SessionState.SPEAKING
        assert backend.spoken == ["You said: tell me a long story"]

        # User speaks while Loupe is talking -> immediate barge-in.
        await bus.emit(EventType.SPEECH_START, source="ears.vad")
        assert session.state == SessionState.LISTENING
        assert backend.stop_calls >= 1
        assert len(barge_ins) == 1
    finally:
        session.detach()


async def test_echo_brain_completes_full_voice_loop() -> None:
    bus = EventBus()
    backend = _FakeTTSBackend()
    speaker = Speaker(backend=backend, bus=bus)
    session = Session(
        bus=bus,
        follow_up_s=8.0,
        chime=lambda: None,
        on_transcript=echo_brain,
        on_speak=speaker.speak,
        on_stop_speaking=speaker.stop,
    )
    session.attach()
    try:
        await bus.emit(EventType.WAKE, source="test", model="hey_jarvis")
        await bus.emit(EventType.TRANSCRIPT, source="test", text="hello loupe")
        await asyncio.sleep(0.03)
        assert backend.spoken == ["You said: hello loupe"]
        assert session.state == SessionState.LISTENING
        assert session.follow_up_active
    finally:
        session.detach()
