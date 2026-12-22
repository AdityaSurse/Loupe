"""Tests for Phase 21 shared AgentSession and mode switching (fake mic + fake TTS)."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator
from io import StringIO
from pathlib import Path

from rich.console import Console

from loupe.brain import Agent, ChatMessage, StreamChunk, ToolSchema
from loupe.cli.repl import ReplState, handle_slash_command
from loupe.config import Settings
from loupe.events import EventBus
from loupe.mouth import Speaker
from loupe.session_modes import AgentSession, InputMode
from loupe.tools import (
    AuditLog,
    ConfirmationGate,
    RiskLevel,
    ToolRegistry,
    UndoManager,
    WorkspaceGuard,
    tool,
)


class _EchoProvider:
    name = "fake"
    model = "fake"

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        last = str(messages[-1]["content"])
        yield StreamChunk(
            text=json.dumps({"say": f"Reply: {last}", "show": f"Detailed: {last}"}),
            done=True,
        )


class _FakeTTS:
    name = "fake-tts"

    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stopped = 0

    def is_available(self) -> bool:
        return True

    async def speak(self, text: str, stop_event: asyncio.Event) -> bool:
        self.spoken.append(text)
        return not stop_event.is_set()

    def stop(self) -> None:
        self.stopped += 1


def _make_session(
    tmp_path: Path,
) -> tuple[AgentSession, _FakeTTS, threading.Event, threading.Event]:
    bus = EventBus()
    tts = _FakeTTS()
    speaker = Speaker(backend=tts, bus=bus)
    mic_started = threading.Event()
    mic_stopped = threading.Event()

    def fake_voice_runner(stop_event: threading.Event, _sess: AgentSession) -> None:
        mic_started.set()
        stop_event.wait(timeout=5.0)
        mic_stopped.set()

    registry = ToolRegistry(
        workspace=WorkspaceGuard(tmp_path),
        gate=ConfirmationGate(bus=bus, timeout_s=1.0),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(tmp_path / "logs"),
    )
    agent = Agent(provider=_EchoProvider(), tools=registry.to_agent_tools(), bus=bus)
    session = AgentSession(
        agent=agent,
        registry=registry,
        bus=bus,
        speaker=speaker,
        voice_runner=fake_voice_runner,
    )
    return session, tts, mic_started, mic_stopped


async def test_typing_mode_keeps_mic_off_and_respects_speak_toggle(tmp_path: Path) -> None:
    session, tts, mic_started, _ = _make_session(tmp_path)
    try:
        assert session.mode == InputMode.TYPING
        assert not session.mic_active
        assert not mic_started.is_set()

        reply = await session.handle_input("hello from keyboard", source="keyboard")
        assert reply.say == "Reply: hello from keyboard"
        assert tts.spoken == []  # not spoken in typing mode by default

        session.set_speak_replies(True)
        await session.handle_input("speak this", source="keyboard")
        assert tts.spoken == ["Reply: speak this"]
    finally:
        session.close()


async def test_mode_switching_preserves_context_and_toggles_fake_mic(tmp_path: Path) -> None:
    session, tts, mic_started, mic_stopped = _make_session(tmp_path)
    transcripts: list[str] = []
    session.on_voice_transcript = transcripts.append
    try:
        await session.handle_input("first typed turn", source="keyboard")
        assert len(session.agent.history) == 2

        # Switch to voice mode -> fake mic starts in background thread, context preserved.
        session.set_mode(InputMode.VOICE)
        assert mic_started.wait(timeout=1.0)
        assert session.mic_active
        assert len(session.agent.history) == 2
        assert "mic:on" in session.toolbar_text()

        # Voice utterance prints "🎙 you: ..." AND speaks reply.
        await session.handle_input("spoken turn", source="voice")
        assert transcripts == ["🎙 you: spoken turn"]
        assert tts.spoken == ["Reply: spoken turn"]

        # Typing while in voice mode hits the exact same session & history.
        await session.handle_input("typed during voice", source="keyboard")
        assert len(session.agent.history) == 6

        # Switching back to typing stops the mic thread without losing context.
        session.set_mode(InputMode.TYPING)
        assert mic_stopped.wait(timeout=1.0)
        assert not session.mic_active
        assert "mic:off" in session.toolbar_text()
        assert len(session.agent.history) == 6
    finally:
        session.close()


async def test_confirm_routes_to_keyboard_or_voice_by_mode(tmp_path: Path) -> None:
    session, tts, _, _ = _make_session(tmp_path)
    asked_keyboard: list[str] = []

    def kb_confirm(summary: str) -> bool:
        asked_keyboard.append(summary)
        return True

    session.on_keyboard_confirm = kb_confirm

    @tool(risk=RiskLevel.WRITE)
    def touch(path: str) -> str:
        """Write a file."""
        return f"touched {path}"

    session.registry.register(touch)
    try:
        # Typing mode -> keyboard confirm.
        out = await session.registry.execute("touch", {"path": "a.txt"})
        assert out == "touched a.txt"
        assert len(asked_keyboard) == 1
        assert tts.spoken == []

        # Voice mode -> spoken confirm prompt ("say confirm or cancel").
        session.set_mode(InputMode.VOICE)
        task = asyncio.create_task(session.registry.execute("touch", {"path": "b.txt"}))
        await asyncio.sleep(0.03)
        assert any("say confirm or cancel" in line for line in tts.spoken)
        session.registry.gate.submit_reply("confirm")
        assert await task == "touched b.txt"
    finally:
        session.close()


def test_slash_speak_and_type_toggle_agent_session(tmp_path: Path) -> None:
    session, _, _, _ = _make_session(tmp_path)
    buf = StringIO()
    console = Console(file=buf, force_terminal=False)
    state = ReplState(settings=Settings(_env_file=None), cwd=tmp_path)  # type: ignore[call-arg]
    try:
        handle_slash_command("/speak on", state, console, agent_session=session)
        assert session.speak_replies is True
        handle_slash_command("/speak off", state, console, agent_session=session)
        assert session.speak_replies is False
        handle_slash_command("/voice", state, console, agent_session=session)
        assert session.mode == InputMode.VOICE
        handle_slash_command("/type", state, console, agent_session=session)
        assert session.mode == InputMode.TYPING
    finally:
        session.close()
