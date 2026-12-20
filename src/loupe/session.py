"""Conversation state machine orchestrating IDLE -> LISTENING -> THINKING -> SPEAKING."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from enum import StrEnum

import numpy as np

from loupe.ears.mic import SAMPLE_RATE
from loupe.ears.recorder import UtteranceRecorder
from loupe.ears.stt import SpeechToText
from loupe.ears.wake import WakeWordDetector
from loupe.errors import friendly_error_message
from loupe.events import Event, EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger

logger = get_logger(__name__)

CANCEL_PHRASES: frozenset[str] = frozenset({"stop", "cancel", "never mind", "nevermind"})
_PUNCT_RE = re.compile(r"[^\w\s']+")
_OPTIONAL_PREFIX_RE = re.compile(r"^(?:hey|ok|okay|loupe|jarvis|please)\s+")


class SessionState(StrEnum):
    """Top-level states for Loupe's hands-free conversation loop."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"


def is_cancel_phrase(text: str) -> bool:
    """Return True if spoken text is a standalone cancel command.

    Recognizes ``stop``, ``cancel``, and ``never mind`` (with optional polite or
    wake prefixes and punctuation) without matching longer commands such as
    ``"stop the docker container"``.
    """
    normalized = " ".join(_PUNCT_RE.sub(" ", text).lower().split())
    if not normalized:
        return False
    if normalized in CANCEL_PHRASES:
        return True
    stripped = _OPTIONAL_PREFIX_RE.sub("", normalized).strip()
    return stripped in CANCEL_PHRASES


def play_wake_chime(sample_rate: int = SAMPLE_RATE) -> None:
    """Play a short, gentle two-tone chime when the wake word fires."""
    try:
        import sounddevice as sd

        tone_len = int(sample_rate * 0.085)
        t = np.linspace(0.0, 0.085, tone_len, endpoint=False, dtype=np.float32)
        env = np.hanning(tone_len).astype(np.float32)
        c5 = np.sin(2.0 * np.pi * 523.25 * t) * env
        g5 = np.sin(2.0 * np.pi * 783.99 * t) * env
        chime = (np.concatenate((c5, g5)) * 0.15).astype(np.float32)
        sd.play(chime, samplerate=sample_rate, blocking=False)
    except Exception as exc:
        logger.debug("Wake chime skipped: %s", exc)


ReplyHandler = Callable[[str], Awaitable[str | None]]
SpeakHandler = Callable[[str], Awaitable[bool | None]]
StopSpeakHandler = Callable[[], None]


async def echo_brain(text: str) -> str:
    """Temporary echo responder used to test the full hands-free voice loop end to end."""
    return f"You said: {text}"


class Session:
    """Coordinates wake detection, follow-up window, turn lifecycle, and spoken cancel.

    Transitions:
    - ``IDLE -> LISTENING`` on wake word (plays wake chime).
    - ``LISTENING -> THINKING`` when a non-cancel transcript arrives.
    - ``THINKING -> SPEAKING`` when an answer is ready.
    - ``SPEAKING -> LISTENING`` after speaking, staying open for ``follow_up_s`` seconds.
    - ``LISTENING -> IDLE`` if no speech starts before ``follow_up_s`` elapses.
    - ``ANY -> IDLE`` when ``"stop"``, ``"cancel"``, or ``"never mind"`` is heard.
    """

    def __init__(
        self,
        *,
        bus: EventBus = default_bus,
        follow_up_s: float = 8.0,
        chime: Callable[[], None] = play_wake_chime,
        on_transcript: ReplyHandler | None = None,
        on_speak: SpeakHandler | None = None,
        on_stop_speaking: StopSpeakHandler | None = None,
    ) -> None:
        self.bus = bus
        self.follow_up_s = follow_up_s
        self._chime = chime
        self._on_transcript = on_transcript
        self._on_speak = on_speak
        self._on_stop_speaking = on_stop_speaking

        self._state: SessionState = SessionState.IDLE
        self._follow_up_task: asyncio.Task[None] | None = None
        self._turn_task: asyncio.Task[None] | None = None
        self._attached: bool = False

    @property
    def state(self) -> SessionState:
        """Current conversation state."""
        return self._state

    @property
    def follow_up_active(self) -> bool:
        """Whether the post-response follow-up timer is currently counting down."""
        return self._follow_up_task is not None and not self._follow_up_task.done()

    def attach(self) -> None:
        """Subscribe the session state machine to the event bus."""
        if self._attached:
            return
        self.bus.subscribe(EventType.WAKE, self._handle_wake)
        self.bus.subscribe(EventType.SPEECH_START, self._handle_speech_start)
        self.bus.subscribe(EventType.TRANSCRIPT, self._handle_transcript)
        self._attached = True

    def detach(self) -> None:
        """Unsubscribe from the event bus and cancel pending background tasks."""
        if self._attached:
            self.bus.unsubscribe(EventType.WAKE, self._handle_wake)
            self.bus.unsubscribe(EventType.SPEECH_START, self._handle_speech_start)
            self.bus.unsubscribe(EventType.TRANSCRIPT, self._handle_transcript)
            self._attached = False
        self._cancel_follow_up()
        self._cancel_turn()

    def _cancel_follow_up(self) -> None:
        task = self._follow_up_task
        self._follow_up_task = None
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()

    def _cancel_turn(self) -> None:
        task = self._turn_task
        self._turn_task = None
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()

    def _start_follow_up(self) -> None:
        self._cancel_follow_up()
        self._follow_up_task = asyncio.create_task(self._follow_up_timeout())

    async def _follow_up_timeout(self) -> None:
        try:
            await asyncio.sleep(self.follow_up_s)
        except asyncio.CancelledError:
            return
        if self._state == SessionState.LISTENING:
            await self.transition(SessionState.IDLE, reason="follow_up_timeout")

    async def transition(self, new_state: SessionState, *, reason: str = "") -> bool:
        """Move to ``new_state`` and emit a ``state_change`` event on the bus."""
        if new_state == self._state:
            return False
        previous = self._state
        if previous == SessionState.LISTENING and new_state != SessionState.LISTENING:
            self._cancel_follow_up()
        self._state = new_state
        await self.bus.emit(
            EventType.STATE_CHANGE,
            source="session",
            **{"from": previous.value, "to": new_state.value, "reason": reason},
        )
        return True

    def _stop_audio(self) -> None:
        if self._on_stop_speaking is not None:
            self._on_stop_speaking()

    async def barge_in(self, *, reason: str = "speech_start") -> None:
        """Stop playback immediately and switch from ``SPEAKING`` back to ``LISTENING``."""
        if self._state != SessionState.SPEAKING:
            return
        self._stop_audio()
        self._cancel_turn()
        self._cancel_follow_up()
        await self.bus.emit(EventType.BARGE_IN, source="session", reason=reason)
        await self.transition(SessionState.LISTENING, reason="barge_in")

    async def cancel(self, *, reason: str = "cancel") -> None:
        """Abort the active task from any state and return immediately to ``IDLE``."""
        self._stop_audio()
        self._cancel_follow_up()
        self._cancel_turn()
        await self.bus.emit(EventType.CANCEL, source="session", reason=reason)
        if self._state != SessionState.IDLE:
            await self.transition(SessionState.IDLE, reason=reason)

    async def start_speaking(self, text: str) -> None:
        """Transition into ``SPEAKING`` and emit ``speak`` when no speaker handler owns it."""
        await self.transition(SessionState.SPEAKING, reason="answer_ready")
        if self._on_speak is None:
            await self.bus.emit(EventType.SPEAK, source="session", text=text)

    async def finish_speaking(self) -> None:
        """Leave ``SPEAKING`` into ``LISTENING`` and open the follow-up window."""
        if self._state != SessionState.SPEAKING:
            return
        await self.transition(SessionState.LISTENING, reason="follow_up")
        self._start_follow_up()

    async def _handle_wake(self, event: Event) -> None:
        if self._state != SessionState.IDLE:
            return
        self._chime()
        model = str(event.payload.get("model", "wake"))
        await self.transition(SessionState.LISTENING, reason=f"wake:{model}")

    async def _handle_speech_start(self, _event: Event) -> None:
        if self._state == SessionState.LISTENING:
            self._cancel_follow_up()
        elif self._state == SessionState.SPEAKING:
            await self.barge_in(reason="speech_start")

    async def _handle_transcript(self, event: Event) -> None:
        text = str(event.payload.get("text", "")).strip()
        if not text:
            return

        if is_cancel_phrase(text):
            await self.cancel(reason=f"spoken:{text.lower()}")
            return

        if self._state != SessionState.LISTENING:
            return

        self._cancel_follow_up()
        await self.transition(SessionState.THINKING, reason="transcript")
        if self._on_transcript is not None:
            self._turn_task = asyncio.create_task(self._run_turn(text))

    async def _run_turn(self, text: str) -> None:
        assert self._on_transcript is not None
        try:
            reply = await self._on_transcript(text)
            if self._state != SessionState.THINKING:
                return
            if reply:
                await self.start_speaking(reply)
                if self._on_speak is not None:
                    await self._on_speak(reply)
                if self._state == SessionState.SPEAKING:
                    await self.finish_speaking()
            else:
                await self.transition(SessionState.LISTENING, reason="follow_up")
                self._start_follow_up()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.error("Session turn failed: %s", exc, exc_info=exc)
            spoken_error = friendly_error_message(exc)
            await self.bus.emit(
                EventType.ERROR,
                source="session",
                error=str(exc),
                spoken=spoken_error,
            )
            if self._state == SessionState.THINKING:
                await self.start_speaking(spoken_error)
                if self._on_speak is not None:
                    await self._on_speak(spoken_error)
            await self.transition(SessionState.IDLE, reason="error")

    async def run(
        self,
        frames: AsyncIterator[np.ndarray],
        *,
        wake: WakeWordDetector,
        recorder: UtteranceRecorder,
        stt: SpeechToText,
    ) -> None:
        """Drive the full hands-free loop over an async stream of 30 ms audio frames."""
        self.attach()
        stt_tasks: set[asyncio.Task[object]] = set()
        last_state = self._state

        try:
            async for frame in frames:
                if self._state != last_state:
                    if self._state == SessionState.IDLE:
                        recorder.reset()
                        recorder.vad.reset()
                        wake.reset()
                    elif last_state == SessionState.IDLE and self._state == SessionState.LISTENING:
                        recorder.reset()
                        recorder.vad.reset()
                    last_state = self._state

                if self._state == SessionState.IDLE:
                    await wake.process_frame(frame)
                    continue

                _, utterance = await recorder.feed(frame)
                if utterance is not None:
                    task = asyncio.create_task(stt.transcribe(utterance))
                    stt_tasks.add(task)
                    task.add_done_callback(stt_tasks.discard)
        finally:
            for task in list(stt_tasks):
                task.cancel()
            if stt_tasks:
                await asyncio.gather(*stt_tasks, return_exceptions=True)
            self.detach()
