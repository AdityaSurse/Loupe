"""Voice activity detection using silero-vad with pre-roll buffering and event emission."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from loupe.ears.mic import FRAME_MS, SAMPLE_RATE
from loupe.events import EventBus, EventType
from loupe.events import bus as default_bus

VAD_WINDOW_SAMPLES_16K: int = 512
VAD_WINDOW_SAMPLES_8K: int = 256


class SpeechProbDetector(Protocol):
    """Minimal protocol for a frame-level speech probability detector."""

    def __call__(self, chunk: np.ndarray) -> float: ...

    def reset(self) -> None: ...


class SileroVAD:
    """Lazy wrapper around ``silero-vad`` running via ONNX Runtime."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, *, onnx: bool = True) -> None:
        if sample_rate not in (8_000, 16_000):
            raise ValueError(f"SileroVAD supports 8000 or 16000 Hz, got {sample_rate}")
        self.sample_rate = sample_rate
        self.onnx = onnx
        self.window_samples = (
            VAD_WINDOW_SAMPLES_16K if sample_rate == 16_000 else VAD_WINDOW_SAMPLES_8K
        )
        self._model: object | None = None

    def _ensure_model(self) -> object:
        if self._model is None:
            from silero_vad import load_silero_vad

            self._model = load_silero_vad(onnx=self.onnx)
        return self._model

    def __call__(self, chunk: np.ndarray) -> float:
        import torch

        model = self._ensure_model()
        audio = np.asarray(chunk, dtype=np.float32)
        tensor = torch.from_numpy(audio)
        prob = model(tensor, self.sample_rate)  # type: ignore[operator]
        return float(prob.item())

    def reset(self) -> None:
        if self._model is not None:
            self._model.reset_states()  # type: ignore[attr-defined]


@dataclass(frozen=True, slots=True)
class VADResult:
    """Result emitted for each processed audio frame."""

    is_speech: bool
    probability: float
    event: EventType | None = None
    pre_roll: tuple[np.ndarray, ...] = ()


class VoiceActivityDetector:
    """Runs Silero VAD over 30 ms frames, keeping a pre-roll buffer and emitting events.

    Incoming frames (480 samples at 16 kHz / 30 ms) are accumulated into exact
    512-sample windows required by Silero VAD v5/v6.
    """

    def __init__(
        self,
        *,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = FRAME_MS,
        threshold: float = 0.5,
        silence_ms: int = 700,
        pre_roll_ms: int = 300,
        bus: EventBus | None = default_bus,
        detector: SpeechProbDetector | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.threshold = threshold
        self.silence_ms = silence_ms
        self.pre_roll_ms = pre_roll_ms
        self.bus = bus
        self._detector: SpeechProbDetector = detector or SileroVAD(sample_rate=sample_rate)
        self._window_samples = getattr(
            self._detector,
            "window_samples",
            VAD_WINDOW_SAMPLES_16K if sample_rate == 16_000 else VAD_WINDOW_SAMPLES_8K,
        )

        pre_roll_frames = max(0, round(pre_roll_ms / frame_ms))
        self._pre_roll: deque[np.ndarray] = deque(maxlen=pre_roll_frames)
        self._pending: np.ndarray = np.empty(0, dtype=np.float32)
        self._last_prob: float = 0.0
        self._in_speech: bool = False
        self._silence_ms_accum: float = 0.0

    @property
    def in_speech(self) -> bool:
        """Return whether the detector is currently inside an active utterance."""
        return self._in_speech

    def reset(self) -> None:
        """Clear buffered audio and reset internal VAD state."""
        self._pre_roll.clear()
        self._pending = np.empty(0, dtype=np.float32)
        self._last_prob = 0.0
        self._in_speech = False
        self._silence_ms_accum = 0.0
        self._detector.reset()

    def _score_frame(self, frame: np.ndarray) -> float:
        audio = np.asarray(frame, dtype=np.float32).reshape(-1)
        if self._pending.size:
            self._pending = np.concatenate((self._pending, audio))
        else:
            self._pending = audio

        probs: list[float] = []
        win = self._window_samples
        while self._pending.size >= win:
            chunk = self._pending[:win]
            self._pending = self._pending[win:]
            probs.append(float(self._detector(chunk)))

        if probs:
            self._last_prob = max(probs)
        return self._last_prob

    async def process_frame(self, frame: np.ndarray) -> VADResult:
        """Analyze one audio frame and emit ``speech_start`` / ``speech_end`` transitions."""
        mono = np.asarray(frame, dtype=np.float32).reshape(-1)
        prob = self._score_frame(mono)
        is_voiced = prob >= self.threshold
        frame_duration_ms = (mono.size / self.sample_rate) * 1000.0 if mono.size else self.frame_ms

        if not self._in_speech:
            if is_voiced:
                pre_roll = tuple(self._pre_roll)
                self._pre_roll.clear()
                self._in_speech = True
                self._silence_ms_accum = 0.0
                if self.bus is not None:
                    await self.bus.emit(
                        EventType.SPEECH_START,
                        source="ears.vad",
                        probability=round(prob, 4),
                        pre_roll_ms=self.pre_roll_ms,
                        pre_roll_frames=len(pre_roll),
                    )
                return VADResult(
                    is_speech=True,
                    probability=prob,
                    event=EventType.SPEECH_START,
                    pre_roll=pre_roll,
                )

            self._pre_roll.append(mono.copy())
            return VADResult(is_speech=False, probability=prob)

        if is_voiced:
            self._silence_ms_accum = 0.0
            return VADResult(is_speech=True, probability=prob)

        self._silence_ms_accum += frame_duration_ms
        if self._silence_ms_accum >= self.silence_ms:
            silence_ms = round(self._silence_ms_accum, 1)
            self._in_speech = False
            self._silence_ms_accum = 0.0
            if self.bus is not None:
                await self.bus.emit(
                    EventType.SPEECH_END,
                    source="ears.vad",
                    probability=round(prob, 4),
                    silence_ms=silence_ms,
                )
            return VADResult(is_speech=False, probability=prob, event=EventType.SPEECH_END)

        return VADResult(is_speech=True, probability=prob)
