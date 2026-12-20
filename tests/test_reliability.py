"""Tests for Phase 16 (failure handling, latency metrics, CLI smoke checks, voice evals)."""

from __future__ import annotations

import asyncio
import urllib.error
from pathlib import Path

import httpx
from typer.testing import CliRunner

from loupe.cli import app
from loupe.errors import friendly_error_message
from loupe.events import Event, EventBus, EventType
from loupe.metrics import LatencyTracker
from loupe.session import Session, SessionState


class _FakePortAudioError(Exception):
    pass


def test_friendly_error_messages_are_single_spoken_sentences() -> None:
    mic_msg = friendly_error_message(_FakePortAudioError("No input device"))
    assert "microphone" in mic_msg.lower()
    assert mic_msg.count(".") == 1

    ollama_msg = friendly_error_message(httpx.ConnectError("Connection refused"))
    assert "ollama" in ollama_msg.lower()
    assert ollama_msg.count(".") == 1

    urllib_msg = friendly_error_message(urllib.error.URLError("down"))
    assert "ollama" in urllib_msg.lower()

    req = httpx.Request("POST", "https://router.huggingface.co/v1/chat/completions")
    rl_resp = httpx.Response(429, request=req)
    rl_msg = friendly_error_message(httpx.HTTPStatusError("429", request=req, response=rl_resp))
    assert "rate-limit" in rl_msg.lower()

    auth_resp = httpx.Response(401, request=req)
    auth_msg = friendly_error_message(httpx.HTTPStatusError("401", request=req, response=auth_resp))
    assert "token" in auth_msg.lower()

    timeout_msg = friendly_error_message(httpx.ReadTimeout("timed out"))
    assert "too long" in timeout_msg.lower()

    assert "went wrong" in friendly_error_message(RuntimeError("boom")).lower()


async def test_session_speaks_friendly_error_instead_of_crashing() -> None:
    bus = EventBus()
    spoken: list[str] = []
    errors: list[Event] = []

    async def boom(_text: str) -> str:
        raise httpx.ConnectError("refused")

    async def on_speak(text: str) -> bool:
        spoken.append(text)
        return True

    async def on_error(event: Event) -> None:
        errors.append(event)

    bus.subscribe(EventType.ERROR, on_error)
    session = Session(
        bus=bus,
        chime=lambda: None,
        on_transcript=boom,
        on_speak=on_speak,
    )
    session.attach()
    try:
        await bus.emit(EventType.WAKE, source="test", model="hey_jarvis")
        await bus.emit(EventType.TRANSCRIPT, source="test", text="hello")
        await asyncio.sleep(0.03)
        assert session.state == SessionState.IDLE
        assert len(errors) == 1
        assert len(spoken) == 1
        assert "ollama" in spoken[0].lower()
    finally:
        session.detach()


async def test_latency_tracker_measures_speech_end_to_first_word() -> None:
    now = 10.0
    recorded: list[tuple[float, bool]] = []

    def clock() -> float:
        return now

    tracker = LatencyTracker(
        goal_s=2.0,
        clock=clock,
        on_sample=lambda elapsed, ok: recorded.append((elapsed, ok)),
    )
    bus = EventBus()
    tracker.attach(bus)

    await bus.emit(EventType.SPEECH_END, source="ears.vad")
    now = 11.2
    await bus.emit(EventType.SPEAK, source="mouth.tts", text="First sentence.")
    assert tracker.last_s is not None
    assert abs(tracker.last_s - 1.2) < 1e-6
    assert recorded == [(tracker.last_s, True)]
    assert "[OK]" in tracker.format_last()

    await bus.emit(EventType.SPEECH_END, source="ears.vad")
    now = 13.7
    await bus.emit(EventType.SPEAK, source="mouth.tts", text="Slow reply.")
    assert "[SLOW]" in tracker.format_last()
    assert tracker.average_s is not None
    tracker.detach(bus)


def test_cli_version_and_doctor_smoke() -> None:
    runner = CliRunner()
    ver = runner.invoke(app, ["version"])
    assert ver.exit_code == 0
    assert "loupe-agent" in ver.stdout

    doc = runner.invoke(app, ["doctor"])
    # May exit 1 in CI/sandbox without mic or Ollama, but must print the table cleanly.
    assert "Loupe Doctor" in doc.stdout
    assert "Python >= 3.11" in doc.stdout


def test_voice_eval_fixtures_manifest_has_20_wavs() -> None:
    voice_dir = Path(__file__).parent / "fixtures" / "voice"
    manifest = voice_dir / "manifest.json"
    assert manifest.is_file()
    wavs = sorted(voice_dir.glob("*.wav"))
    assert len(wavs) == 20
