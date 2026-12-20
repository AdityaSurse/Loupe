"""Wake-word detection powered by openWakeWord with configurable custom model paths."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from loupe.ears.mic import SAMPLE_RATE
from loupe.events import EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger

logger = get_logger(__name__)

DEFAULT_WAKE_MODEL: str = "hey_jarvis"
WAKE_CHUNK_SAMPLES: int = 1280  # 80 ms at 16 kHz (required by openWakeWord)


class WakePredictor(Protocol):
    """Minimal protocol for a wake-word score predictor."""

    def predict(self, pcm_int16: np.ndarray) -> dict[str, float]: ...

    def reset(self) -> None: ...


class _OpenWakeWordPredictor:
    """Lazy wrapper around ``openwakeword.model.Model`` running ONNX inference."""

    def __init__(self, *, model_name: str, model_path: Path | None) -> None:
        self.model_name = model_name
        self.model_path = model_path
        self._model: object | None = None

    def _ensure_model(self) -> object:
        if self._model is None:
            from openwakeword.model import Model  # type: ignore[import-not-found]

            target = str(self.model_path) if self.model_path is not None else self.model_name
            self._model = Model(wakeword_models=[target], inference_framework="onnx")
            logger.info("Loaded openWakeWord model: %s", target)
        return self._model

    def predict(self, pcm_int16: np.ndarray) -> dict[str, float]:
        model = self._ensure_model()
        scores = model.predict(pcm_int16)  # type: ignore[attr-defined]
        return {str(k): float(v) for k, v in scores.items()}

    def reset(self) -> None:
        if self._model is not None:
            self._model.reset()  # type: ignore[attr-defined]


class WakeWordDetector:
    """Detects a wake phrase over 16 kHz mono float32 frames and emits ``wake`` events.

    Defaults to the built-in ``hey_jarvis`` placeholder model until a custom
    ``hey_loupe.onnx`` model is provided via ``model_path`` (see
    ``docs/train_wake_word.md``).
    """

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_WAKE_MODEL,
        model_path: str | Path | None = None,
        threshold: float = 0.5,
        cooldown_s: float = 1.5,
        sample_rate: int = SAMPLE_RATE,
        bus: EventBus | None = default_bus,
        predictor: WakePredictor | None = None,
    ) -> None:
        self.model_name = model_name
        self.model_path = Path(model_path).expanduser() if model_path else None
        self.threshold = threshold
        self.cooldown_samples = int(cooldown_s * sample_rate)
        self.sample_rate = sample_rate
        self.bus = bus
        self._predictor: WakePredictor = predictor or _OpenWakeWordPredictor(
            model_name=model_name,
            model_path=self.model_path,
        )
        self._pending: np.ndarray = np.empty(0, dtype=np.float32)
        self._cooldown_remaining: int = 0
        self._last_score: float = 0.0

    @property
    def label(self) -> str:
        """Human-readable identifier of the active wake-word model."""
        if self.model_path is not None:
            return self.model_path.stem
        return self.model_name

    @property
    def last_score(self) -> float:
        """Highest wake-word score observed on the most recent frame."""
        return self._last_score

    def reset(self) -> None:
        """Clear pending audio, cooldown counter, and predictor state."""
        self._pending = np.empty(0, dtype=np.float32)
        self._cooldown_remaining = 0
        self._last_score = 0.0
        self._predictor.reset()

    async def process_frame(self, frame: np.ndarray) -> bool:
        """Score one float32 audio frame and emit ``EventType.WAKE`` on detection."""
        mono = np.asarray(frame, dtype=np.float32).reshape(-1)
        if mono.size == 0:
            return False

        if self._cooldown_remaining > 0:
            self._cooldown_remaining = max(0, self._cooldown_remaining - mono.size)

        self._pending = np.concatenate((self._pending, mono)) if self._pending.size else mono
        detected = False
        best_label = self.label
        best_score = 0.0

        while self._pending.size >= WAKE_CHUNK_SAMPLES:
            chunk = self._pending[:WAKE_CHUNK_SAMPLES]
            self._pending = self._pending[WAKE_CHUNK_SAMPLES:]
            pcm16 = np.clip(chunk, -1.0, 1.0)
            pcm16 = (pcm16 * 32767.0).astype(np.int16)

            scores = self._predictor.predict(pcm16)
            if not scores:
                continue
            label, score = max(scores.items(), key=lambda item: item[1])
            if score > best_score:
                best_score = score
                best_label = label

            if score >= self.threshold and self._cooldown_remaining == 0:
                detected = True
                self._cooldown_remaining = self.cooldown_samples

        self._last_score = best_score

        if detected and self.bus is not None:
            await self.bus.emit(
                EventType.WAKE,
                source="ears.wake",
                model=best_label,
                score=round(best_score, 4),
            )
        return detected
