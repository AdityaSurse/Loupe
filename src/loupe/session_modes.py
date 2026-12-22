"""Shared dual-mode AgentSession orchestrating typing mode and background voice mode."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from loupe.brain import Agent, AgentReply
from loupe.errors import friendly_error_message
from loupe.events import Event, EventBus, EventType
from loupe.log import get_logger
from loupe.memory import MemoryStore
from loupe.mouth import Speaker
from loupe.tools import ToolRegistry, parse_confirmation

logger = get_logger(__name__)


class InputMode(StrEnum):
    """Active input mode for a unified Loupe session."""

    TYPING = "typing"
    VOICE = "voice"


ConfirmPromptFn = Callable[[str], bool]
VoiceRunnerFn = Callable[[threading.Event, "AgentSession"], None]
OutputFn = Callable[[str], None]


@dataclass
class AgentSession:
    """One shared session (history, workspace, undo, memory) driven by keyboard and/or voice.

    The microphone loop runs **only** while ``mode == InputMode.VOICE`` in a
    dedicated background thread. Switching between ``/type`` and ``/voice``
    never clears conversation history, workspace root, undo snapshots, or memory.
    """

    agent: Agent
    registry: ToolRegistry
    bus: EventBus
    memory: MemoryStore | None = None
    session_id: int | None = None
    speaker: Speaker | None = None
    mode: InputMode = InputMode.TYPING
    speak_replies: bool = False
    voice_state: str = "idle"
    history: list[tuple[str, str]] = field(default_factory=list)

    on_voice_transcript: OutputFn | None = None
    on_reply_text: OutputFn | None = None
    on_keyboard_confirm: ConfirmPromptFn | None = None
    voice_runner: VoiceRunnerFn | None = None

    _turn_lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
    _main_loop: asyncio.AbstractEventLoop | None = field(default=None, init=False, repr=False)
    _voice_stop: threading.Event | None = field(default=None, init=False, repr=False)
    _voice_thread: threading.Thread | None = field(default=None, init=False, repr=False)
    _state_attached: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self._attach_state_listener()
        self._wire_confirmation_gate()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Bind the primary REPL event loop so background voice turns dispatch thread-safely."""
        self._main_loop = loop

    @property
    def mic_active(self) -> bool:
        """Whether the background voice thread (microphone) is currently running."""
        return self._voice_thread is not None and self._voice_thread.is_alive()

    @property
    def should_speak(self) -> bool:
        """Voice mode always speaks; typing mode speaks only when ``/speak on`` is active."""
        return self.mode == InputMode.VOICE or self.speak_replies

    def _attach_state_listener(self) -> None:
        if self._state_attached:
            return

        async def _on_state(event: Event) -> None:
            new_state = str(event.payload.get("to", "")).lower()
            if new_state in ("idle", "listening", "thinking", "speaking"):
                self.voice_state = new_state

        self.bus.subscribe(EventType.STATE_CHANGE, _on_state)
        self._state_attached = True

    def _wire_confirmation_gate(self) -> None:
        """Route WRITE/DESTRUCTIVE confirmations to keyboard or voice based on active mode."""

        async def _prompt_confirm(summary: str) -> None:
            if self.mode == InputMode.VOICE:
                prompt = f"{summary.rstrip('?. ')} — say confirm or cancel."
                if self.speaker is not None:
                    await self.speaker.speak(prompt)
                return

            # Typing mode: ask "Proceed? [y/N]" on the keyboard and feed result to gate.
            approved = False
            if self.on_keyboard_confirm is not None:
                approved = self.on_keyboard_confirm(summary)
            self.registry.gate.submit_reply("confirm" if approved else "cancel")

        self.registry.gate._speak = _prompt_confirm  # type: ignore[attr-defined]

    def set_speak_replies(self, enabled: bool) -> None:
        """Toggle spoken replies in typing mode (``/speak on|off``)."""
        self.speak_replies = enabled

    def set_mode(self, mode: InputMode | str) -> InputMode:
        """Switch between ``typing`` and ``voice`` without losing any session context."""
        target = mode if isinstance(mode, InputMode) else InputMode(mode.lower())
        if target == self.mode:
            if target == InputMode.VOICE and not self.mic_active:
                self.start_voice()
            return self.mode

        if target == InputMode.VOICE:
            self.mode = InputMode.VOICE
            self.start_voice()
        else:
            self.stop_voice()
            self.mode = InputMode.TYPING
            self.voice_state = "idle"
        self._emit_mode_change()
        return self.mode

    def _emit_mode_change(self) -> None:
        if self._main_loop is not None and self._main_loop.is_running():
            asyncio.run_coroutine_threadsafe(
                self.bus.emit(
                    EventType.MODE_CHANGE,
                    source="session_modes",
                    mode=self.mode.value,
                    mic_active=self.mic_active,
                ),
                self._main_loop,
            )

    def start_voice(self) -> bool:
        """Start the background voice loop thread if not already running."""
        if self.mic_active:
            return False
        stop_event = threading.Event()
        self._voice_stop = stop_event
        runner = self.voice_runner or _default_voice_runner
        thread = threading.Thread(
            target=runner,
            args=(stop_event, self),
            name="loupe-voice-loop",
            daemon=True,
        )
        self._voice_thread = thread
        self.voice_state = "listening"
        thread.start()
        return True

    def stop_voice(self, *, timeout_s: float = 2.0) -> None:
        """Stop the background voice thread and turn the microphone off."""
        stop_event = self._voice_stop
        thread = self._voice_thread
        if stop_event is not None:
            stop_event.set()
        if self.speaker is not None:
            self.speaker.stop()
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout_s)
        self._voice_thread = None
        self._voice_stop = None
        self.voice_state = "idle"

    def close(self) -> None:
        """Shut down background voice thread and close SQLite memory store."""
        self.stop_voice()
        if self.memory is not None:
            self.memory.close()

    def toolbar_text(self) -> str:
        """Short status string rendered in the prompt_toolkit bottom toolbar."""
        speak_flag = "on" if self.should_speak else "off"
        mic_label = "mic:on" if self.mic_active else "mic:off"
        return (
            f"mode: {self.mode.value}  |  voice: {self.voice_state}  "
            f"|  {mic_label}  |  speak: {speak_flag}"
        )

    async def handle_input(
        self,
        text: str,
        *,
        source: str = "keyboard",
        display_text: str | None = None,
    ) -> AgentReply:
        """Run one turn from either keyboard or voice against the shared session."""
        shown = (display_text if display_text is not None else text).strip()

        if source == "voice" and shown:
            if self.on_voice_transcript is not None:
                self.on_voice_transcript(f"🎙 you: {shown}")
            # Resolve pending voice confirmation before treating as a new turn.
            if self.registry.gate.is_waiting:
                decision = parse_confirmation(shown)
                if decision is not None:
                    self.registry.gate.submit_reply(shown)
                    return AgentReply(say="", show="")

        async with self._turn_lock:
            self.voice_state = "thinking"
            self.history.append(("user", shown))
            if self.memory is not None and self.session_id is not None:
                self.memory.add_message(self.session_id, "user", shown)
            if source in ("keyboard", "terminal") and shown:
                await self.bus.emit(
                    EventType.TRANSCRIPT,
                    source=source,
                    text=shown,
                    language="en",
                    duration=0.0,
                )

            try:
                reply = await self.agent.run(text)
            except Exception as exc:
                spoken = friendly_error_message(exc)
                reply = AgentReply(say=spoken, show=spoken)

            self.history.append(("loupe", reply.show or reply.say))
            if self.memory is not None and self.session_id is not None:
                self.memory.add_message(self.session_id, "assistant", reply.show or reply.say)

            if self.on_reply_text is not None and (reply.show or reply.say):
                self.on_reply_text(reply.show or reply.say)

            if self.should_speak and self.speaker is not None and reply.say:
                self.voice_state = "speaking"
                try:
                    await self.speaker.speak(reply.say)
                finally:
                    self.voice_state = "listening" if self.mic_active else "idle"
            else:
                self.voice_state = "listening" if self.mic_active else "idle"

            return reply

    def submit_voice_utterance(
        self,
        text: str,
        *,
        loop: asyncio.AbstractEventLoop,
    ) -> Awaitable[AgentReply] | Any:
        """Schedule a voice transcript onto the main REPL event loop safely."""
        return asyncio.run_coroutine_threadsafe(
            self.handle_input(text, source="voice"),
            loop,
        )


def _default_voice_runner(stop_event: threading.Event, session: AgentSession) -> None:
    """Default background voice loop running Phase 5 wake + VAD + STT until stopped."""
    from loupe.config import load_settings
    from loupe.ears import (
        MicStream,
        SpeechToText,
        UtteranceRecorder,
        VoiceActivityDetector,
        WakeWordDetector,
        create_stt_backend,
    )

    settings = load_settings()

    async def _loop() -> None:
        wake = WakeWordDetector(
            model_name=settings.wake_word,
            model_path=settings.wake_model_path,
            bus=session.bus,
        )
        vad = VoiceActivityDetector(bus=session.bus)
        recorder = UtteranceRecorder(vad)
        stt = SpeechToText(backend=create_stt_backend(model=settings.stt_model), bus=session.bus)

        active_command = False
        async with MicStream() as mic:
            while not stop_event.is_set():
                try:
                    frame = await asyncio.wait_for(mic.read(), timeout=0.1)
                except TimeoutError:
                    continue

                if not active_command:
                    session.voice_state = "idle"
                    if await wake.process_frame(frame):
                        active_command = True
                        recorder.reset()
                        vad.reset()
                        session.voice_state = "listening"
                    continue

                session.voice_state = "listening"
                _, utterance = await recorder.feed(frame)
                if utterance is None:
                    continue
                transcript = await stt.transcribe(utterance)
                if transcript is None or not transcript.text.strip():
                    continue
                if session._main_loop is not None and session._main_loop.is_running():
                    fut = session.submit_voice_utterance(transcript.text, loop=session._main_loop)
                    await asyncio.to_thread(fut.result)
                else:
                    await session.handle_input(transcript.text, source="voice")
                active_command = False

    try:
        asyncio.run(_loop())
    except Exception as exc:
        logger.warning("Voice loop stopped: %s", friendly_error_message(exc))
        session.voice_state = "idle"
