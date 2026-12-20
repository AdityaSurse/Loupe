"""Speech-to-text backends (mlx-whisper on Apple Silicon, faster-whisper int8 fallback)."""

from __future__ import annotations

import asyncio
import importlib.util
import platform
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from loupe.ears.mic import SAMPLE_RATE
from loupe.ears.recorder import UtteranceRecorder
from loupe.events import EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger

logger = get_logger(__name__)

DEFAULT_STT_MODEL: str = "small.en"
DEFAULT_INITIAL_PROMPT: str = "Loupe, Python, README, function, PPT, spreadsheet, commit."
FILLER_WORDS: frozenset[str] = frozenset({"uh", "um", "uhh", "umm", "er", "erm", "hmm"})

_MLX_MODEL_MAP: dict[str, str] = {
    "tiny": "mlx-community/whisper-tiny-mlx",
    "tiny.en": "mlx-community/whisper-tiny.en-mlx",
    "base": "mlx-community/whisper-base-mlx",
    "base.en": "mlx-community/whisper-base.en-mlx",
    "small": "mlx-community/whisper-small-mlx",
    "small.en": "mlx-community/whisper-small.en-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "medium.en": "mlx-community/whisper-medium.en-mlx",
    "large": "mlx-community/whisper-large-v3-mlx",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
    "turbo": "mlx-community/whisper-large-v3-turbo",
}

_PUNCT_RE = re.compile(r"[^\w\s']+")


def is_apple_silicon() -> bool:
    """Return True when running natively on Apple Silicon macOS."""
    return platform.system() == "Darwin" and platform.machine().lower() in ("arm64", "aarch64")


def resolve_mlx_model(model: str) -> str:
    """Map a short Whisper model name (e.g. ``small.en``) to its MLX Hugging Face repo."""
    if "/" in model:
        return model
    return _MLX_MODEL_MAP.get(model, f"mlx-community/whisper-{model}-mlx")


def is_empty_or_filler(text: str) -> bool:
    """Return True if ``text`` is blank, punctuation-only, or contains only filler words."""
    cleaned = _PUNCT_RE.sub(" ", text).lower()
    tokens = [tok for tok in cleaned.split() if tok]
    if not tokens:
        return True
    return all(tok in FILLER_WORDS for tok in tokens)


@dataclass(frozen=True, slots=True)
class Transcript:
    """Structured transcription result for a single spoken utterance."""

    text: str
    language: str
    duration: float
    backend: str


class STTBackend(Protocol):
    """Common interface implemented by local Whisper backends."""

    name: str
    model: str

    def transcribe(
        self,
        audio: np.ndarray,
        *,
        initial_prompt: str = DEFAULT_INITIAL_PROMPT,
        language: str | None = None,
    ) -> tuple[str, str]: ...


class MLXWhisperBackend:
    """Apple Silicon Whisper backend powered by ``mlx-whisper``."""

    name: str = "mlx-whisper"

    def __init__(self, model: str = DEFAULT_STT_MODEL) -> None:
        self.model = model
        self.mlx_model = resolve_mlx_model(model)

    def transcribe(
        self,
        audio: np.ndarray,
        *,
        initial_prompt: str = DEFAULT_INITIAL_PROMPT,
        language: str | None = None,
    ) -> tuple[str, str]:
        import mlx_whisper  # type: ignore[import-not-found]

        resolved_lang = language or ("en" if self.model.endswith(".en") else None)
        result = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self.mlx_model,
            initial_prompt=initial_prompt,
            language=resolved_lang,
            fp16=True,
            verbose=None,
        )
        text = str(result.get("text", "")).strip()
        detected_lang = str(result.get("language") or resolved_lang or "en")
        return text, detected_lang


class FasterWhisperBackend:
    """CPU fallback Whisper backend powered by ``faster-whisper`` with int8 quantization."""

    name: str = "faster-whisper"

    def __init__(
        self,
        model: str = DEFAULT_STT_MODEL,
        *,
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self.model = model
        self.device = device
        self.compute_type = compute_type
        self._whisper: object | None = None

    def _ensure_model(self) -> object:
        if self._whisper is None:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]

            self._whisper = WhisperModel(
                self.model,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._whisper

    def transcribe(
        self,
        audio: np.ndarray,
        *,
        initial_prompt: str = DEFAULT_INITIAL_PROMPT,
        language: str | None = None,
    ) -> tuple[str, str]:
        whisper = self._ensure_model()
        resolved_lang = language or ("en" if self.model.endswith(".en") else None)
        segments, info = whisper.transcribe(  # type: ignore[attr-defined]
            audio,
            initial_prompt=initial_prompt,
            language=resolved_lang,
            vad_filter=False,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        detected_lang = str(getattr(info, "language", None) or resolved_lang or "en")
        return text, detected_lang


def create_stt_backend(
    model: str = DEFAULT_STT_MODEL,
    backend: str = "auto",
) -> STTBackend:
    """Select the best available STT backend (``mlx-whisper`` on Apple Silicon, else int8)."""
    choice = backend.lower().strip()
    if choice == "auto":
        if is_apple_silicon() and importlib.util.find_spec("mlx_whisper") is not None:
            return MLXWhisperBackend(model=model)
        return FasterWhisperBackend(model=model, compute_type="int8")
    if choice in ("mlx", "mlx-whisper"):
        return MLXWhisperBackend(model=model)
    if choice in ("faster", "faster-whisper"):
        return FasterWhisperBackend(model=model, compute_type="int8")
    raise ValueError(f"Unknown STT backend: {backend!r} (expected 'auto', 'mlx', or 'faster')")


class SpeechToText:
    """Transcribes recorded utterances and emits ``transcript`` events on the event bus."""

    def __init__(
        self,
        backend: STTBackend | None = None,
        *,
        model: str = DEFAULT_STT_MODEL,
        sample_rate: int = SAMPLE_RATE,
        initial_prompt: str = DEFAULT_INITIAL_PROMPT,
        language: str | None = None,
        bus: EventBus | None = default_bus,
    ) -> None:
        self.backend: STTBackend = backend or create_stt_backend(model=model)
        self.sample_rate = sample_rate
        self.initial_prompt = initial_prompt
        self.language = language
        self.bus = bus

    async def transcribe(self, audio: np.ndarray) -> Transcript | None:
        """Transcribe one mono float32 utterance and publish a ``transcript`` event.

        Returns ``None`` when the audio is empty or the transcription is blank/filler-only.
        """
        mono = np.asarray(audio, dtype=np.float32).reshape(-1)
        if mono.size == 0:
            return None

        duration = round(mono.size / self.sample_rate, 3)
        raw_text, detected_lang = await asyncio.to_thread(
            self.backend.transcribe,
            mono,
            initial_prompt=self.initial_prompt,
            language=self.language,
        )
        text = " ".join(raw_text.split())
        if is_empty_or_filler(text):
            logger.debug("Ignored empty/filler transcript: %r", raw_text)
            return None

        transcript = Transcript(
            text=text,
            language=detected_lang,
            duration=duration,
            backend=self.backend.name,
        )
        if self.bus is not None:
            await self.bus.emit(
                EventType.TRANSCRIPT,
                source="ears.stt",
                text=transcript.text,
                language=transcript.language,
                duration=transcript.duration,
            )
        return transcript

    async def transcribe_utterances(
        self,
        frames: AsyncIterator[np.ndarray],
        recorder: UtteranceRecorder,
    ) -> AsyncIterator[Transcript]:
        """Continuously record utterances from ``frames`` and yield non-filler transcripts."""
        async for frame in frames:
            _, utterance = await recorder.feed(frame)
            if utterance is None:
                continue
            transcript = await self.transcribe(utterance)
            if transcript is not None:
                yield transcript
