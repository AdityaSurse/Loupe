"""Local text-to-speech (Piper TTS with macOS ``say`` fallback), streaming & barge-in."""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import platform
import re
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

import numpy as np

from loupe.events import EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger

logger = get_logger(__name__)

DEFAULT_VOICE: str = "en_US-lessac-medium"
CODE_SCREEN_PHRASE: str = "I've put the code on screen."

_FENCE_RE = re.compile(r"```[\s\S]*?```|```[\s\S]*$")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
# Absolute/home paths with 3+ segments or long slash-separated paths.
_LONG_PATH_RE = re.compile(
    r"(?:~|/|[A-Za-z]:\\)(?:[^\s/\\]+[/\\]){2,}[^\s`'\"),;:]+|(?:[^\s/\\]+/){3,}[^\s`'\"),;:]+"
)
_MARKDOWN_EMPHASIS_RE = re.compile(r"\*{1,3}([^*]+)\*{1,3}|_{1,2}([^_]+)_{1,2}")
_SENTENCE_END_RE = re.compile(r"([.!?])(?:\s+|$)")
_ABBREVIATIONS: frozenset[str] = frozenset(
    {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "vs", "etc", "e.g", "i.e", "st"}
)
_DUP_PHRASE_RE = re.compile(
    rf"(?:{re.escape(CODE_SCREEN_PHRASE)}\s*){{2,}}",
    re.IGNORECASE,
)


def _replace_long_path(match: re.Match[str]) -> str:
    return f" {CODE_SCREEN_PHRASE} "


def _replace_inline_code(match: re.Match[str]) -> str:
    inner = match.group(1)
    if _LONG_PATH_RE.search(inner) or len(inner) > 40 or "\n" in inner:
        return f" {CODE_SCREEN_PHRASE} "
    return inner


def sanitize_for_speech(text: str) -> str:
    """Strip code blocks, long paths, and markdown so Loupe never reads them aloud."""
    if not text:
        return ""
    cleaned = _FENCE_RE.sub(f" {CODE_SCREEN_PHRASE} ", text)
    cleaned = _INLINE_CODE_RE.sub(_replace_inline_code, cleaned)
    cleaned = _LONG_PATH_RE.sub(_replace_long_path, cleaned)
    cleaned = _MARKDOWN_EMPHASIS_RE.sub(lambda m: m.group(1) or m.group(2) or "", cleaned)
    cleaned = " ".join(cleaned.split())
    cleaned = _DUP_PHRASE_RE.sub(f"{CODE_SCREEN_PHRASE} ", cleaned)
    return cleaned.strip()


def _is_sentence_boundary(buffer: str, punct_index: int) -> bool:
    if buffer[punct_index] != ".":
        return True
    before = buffer[:punct_index]
    # Avoid splitting decimal/version numbers like 3.11.
    if punct_index > 0 and buffer[punct_index - 1].isdigit():
        after = buffer[punct_index + 1 : punct_index + 2]
        if after.isdigit():
            return False
    last_word = before.rsplit(None, 1)[-1].lower().rstrip("(\"'") if before.strip() else ""
    return last_word not in _ABBREVIATIONS


def _pop_complete_sentences(buffer: str) -> tuple[list[str], str]:
    sentences: list[str] = []
    pos = 0
    for match in _SENTENCE_END_RE.finditer(buffer):
        punct_idx = match.start(1)
        if not _is_sentence_boundary(buffer, punct_idx):
            continue
        candidate = sanitize_for_speech(buffer[pos : match.end(1)])
        if candidate:
            sentences.append(candidate)
        pos = match.end()
    return sentences, buffer[pos:]


async def iter_sentences(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    """Yield sanitized speakable sentences incrementally from a streaming text source.

    Buffers fenced code blocks spanning multiple chunks and emits
    ``"I've put the code on screen."`` instead of reading code aloud.
    """
    buffer = ""
    in_fence = False
    last_emitted = ""

    def _emit_ok(sentence: str) -> bool:
        nonlocal last_emitted
        if not sentence:
            return False
        if sentence == CODE_SCREEN_PHRASE and last_emitted == CODE_SCREEN_PHRASE:
            return False
        last_emitted = sentence
        return True

    async for chunk in chunks:
        if not chunk:
            continue
        buffer += chunk

        while True:
            if in_fence:
                close_idx = buffer.find("```")
                if close_idx == -1:
                    buffer = ""
                    break
                buffer = buffer[close_idx + 3 :]
                in_fence = False
                if _emit_ok(CODE_SCREEN_PHRASE):
                    yield CODE_SCREEN_PHRASE
                continue

            open_idx = buffer.find("```")
            if open_idx != -1:
                before = sanitize_for_speech(buffer[:open_idx])
                if _emit_ok(before):
                    yield before
                buffer = buffer[open_idx + 3 :]
                in_fence = True
                continue

            sentences, buffer = _pop_complete_sentences(buffer)
            for sentence in sentences:
                if _emit_ok(sentence):
                    yield sentence
            break

    if in_fence:
        if _emit_ok(CODE_SCREEN_PHRASE):
            yield CODE_SCREEN_PHRASE
        return

    tail = sanitize_for_speech(buffer)
    if _emit_ok(tail):
        yield tail


def _find_piper_model(voice: str, models_dir: Path | None = None) -> Path | None:
    candidate = Path(voice).expanduser()
    if candidate.suffix == ".onnx" and candidate.is_file():
        return candidate

    search_dirs = [
        models_dir or Path("models"),
        Path.home() / ".loupe" / "models",
    ]
    for directory in search_dirs:
        path = directory / f"{voice}.onnx"
        if path.is_file():
            return path
    return None


class TTSBackend(Protocol):
    """Common interface for local speech synthesis backends."""

    name: str

    def is_available(self) -> bool: ...

    async def speak(self, text: str, stop_event: asyncio.Event) -> bool: ...

    def stop(self) -> None: ...


class PiperTTSBackend:
    """Offline neural TTS backend powered by ``piper-tts``."""

    name: str = "piper"

    def __init__(self, voice: str = DEFAULT_VOICE, *, models_dir: Path | None = None) -> None:
        self.voice = voice
        self.models_dir = models_dir
        self._model_path = _find_piper_model(voice, models_dir=models_dir)
        self._piper_voice: object | None = None

    def is_available(self) -> bool:
        if self._model_path is None:
            self._model_path = _find_piper_model(self.voice, models_dir=self.models_dir)
        return self._model_path is not None and importlib.util.find_spec("piper_tts") is not None

    def _ensure_voice(self) -> object:
        if self._piper_voice is None:
            if self._model_path is None:
                raise FileNotFoundError(f"Piper voice model not found: {self.voice}")
            from piper_tts.voice import PiperVoice  # type: ignore[import-not-found]

            self._piper_voice = PiperVoice.load(str(self._model_path))
        return self._piper_voice

    def _synthesize(self, text: str) -> tuple[np.ndarray, int]:
        voice = self._ensure_voice()
        chunks = list(voice.synthesize(text))  # type: ignore[attr-defined]
        if not chunks:
            return np.empty(0, dtype=np.float32), 22_050
        sample_rate = int(chunks[0].sample_rate)
        audio = np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32, copy=False)
        return audio, sample_rate

    async def speak(self, text: str, stop_event: asyncio.Event) -> bool:
        if stop_event.is_set():
            return False

        import sounddevice as sd

        audio, sample_rate = await asyncio.to_thread(self._synthesize, text)
        if audio.size == 0 or stop_event.is_set():
            return not stop_event.is_set()

        duration_s = audio.size / sample_rate
        sd.play(audio, samplerate=sample_rate, blocking=False)
        elapsed = 0.0
        step = 0.02
        while elapsed < duration_s:
            if stop_event.is_set():
                sd.stop()
                return False
            await asyncio.sleep(step)
            elapsed += step
        return True

    def stop(self) -> None:
        try:
            import sounddevice as sd

            sd.stop()
        except Exception as exc:
            logger.debug("sounddevice stop ignored: %s", exc)


class MacSayBackend:
    """Fallback TTS backend using macOS's built-in ``say`` command."""

    name: str = "macos-say"

    def __init__(self, voice: str | None = None) -> None:
        self.voice = voice
        self._proc: asyncio.subprocess.Process | None = None

    def is_available(self) -> bool:
        return platform.system() == "Darwin" and shutil.which("say") is not None

    async def speak(self, text: str, stop_event: asyncio.Event) -> bool:
        if stop_event.is_set():
            return False

        cmd = ["say"]
        if self.voice:
            cmd.extend(["-v", self.voice])
        cmd.append(text)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        self._proc = proc
        wait_task = asyncio.create_task(proc.wait())
        stop_task = asyncio.create_task(stop_event.wait())
        try:
            done, pending = await asyncio.wait(
                {wait_task, stop_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if stop_task in done and proc.returncode is None:
                self._terminate_proc(proc)
                await proc.wait()
                return False
            return proc.returncode == 0
        finally:
            if self._proc is proc:
                self._proc = None

    @staticmethod
    def _terminate_proc(proc: asyncio.subprocess.Process) -> None:
        if proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()

    def stop(self) -> None:
        proc = self._proc
        if proc is not None:
            self._terminate_proc(proc)


def create_tts_backend(
    voice: str = DEFAULT_VOICE,
    *,
    backend: str = "auto",
    models_dir: Path | None = None,
) -> TTSBackend:
    """Choose Piper TTS when the local voice model is present, else fall back to macOS ``say``."""
    choice = backend.lower().strip()
    if choice == "auto":
        piper = PiperTTSBackend(voice=voice, models_dir=models_dir)
        if piper.is_available():
            return piper
        return MacSayBackend()
    if choice == "piper":
        return PiperTTSBackend(voice=voice, models_dir=models_dir)
    if choice in ("say", "macos-say"):
        return MacSayBackend()
    raise ValueError(f"Unknown TTS backend: {backend!r} (expected 'auto', 'piper', or 'say')")


async def _single_chunk(text: str) -> AsyncIterator[str]:
    yield text


class Speaker:
    """High-level speech output coordinator supporting streaming sentences and barge-in."""

    def __init__(
        self,
        backend: TTSBackend | None = None,
        *,
        voice: str = DEFAULT_VOICE,
        bus: EventBus | None = default_bus,
    ) -> None:
        self.backend: TTSBackend = backend or create_tts_backend(voice=voice)
        self.bus = bus
        self._stop_event = asyncio.Event()
        self._speaking = False

    @property
    def is_speaking(self) -> bool:
        """Whether audio playback is currently active."""
        return self._speaking

    def stop(self) -> None:
        """Immediately halt playback and clear any remaining queued sentences."""
        self._stop_event.set()
        self.backend.stop()

    async def speak(self, text: str) -> bool:
        """Speak a complete reply sentence by sentence; returns False if interrupted."""
        return await self.speak_stream(_single_chunk(text))

    async def speak_stream(self, chunks: AsyncIterator[str]) -> bool:
        """Speak sanitized sentences as text chunks arrive; returns False if interrupted."""
        self._stop_event.clear()
        self._speaking = True
        try:
            async for sentence in iter_sentences(chunks):
                if self._stop_event.is_set():
                    return False
                if self.bus is not None:
                    await self.bus.emit(
                        EventType.SPEAK,
                        source="mouth.tts",
                        text=sentence,
                        backend=self.backend.name,
                    )
                completed = await self.backend.speak(sentence, self._stop_event)
                if not completed or self._stop_event.is_set():
                    return False
            return True
        finally:
            self._speaking = False
