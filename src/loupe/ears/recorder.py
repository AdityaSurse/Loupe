"""Utterance recorder collecting audio between speech_start and speech_end."""

from __future__ import annotations

from collections.abc import AsyncIterator

import numpy as np

from loupe.ears.vad import VADResult, VoiceActivityDetector
from loupe.events import EventType


class UtteranceRecorder:
    """Collects one complete utterance (including VAD pre-roll) as a 1D float32 array."""

    def __init__(
        self,
        vad: VoiceActivityDetector,
        *,
        max_duration_s: float = 30.0,
    ) -> None:
        self.vad = vad
        self.max_samples = int(vad.sample_rate * max_duration_s)
        self._chunks: list[np.ndarray] = []
        self._collected_samples: int = 0
        self._recording: bool = False

    @property
    def is_recording(self) -> bool:
        """Return whether an utterance is currently being accumulated."""
        return self._recording

    def reset(self) -> None:
        """Discard any in-progress utterance buffer."""
        self._chunks.clear()
        self._collected_samples = 0
        self._recording = False

    def _append(self, frame: np.ndarray) -> None:
        mono = np.asarray(frame, dtype=np.float32).reshape(-1)
        if mono.size == 0:
            return
        self._chunks.append(mono.copy())
        self._collected_samples += mono.size

    def _finalize(self) -> np.ndarray:
        audio = (
            np.concatenate(self._chunks).astype(np.float32, copy=False)
            if self._chunks
            else np.empty(0, dtype=np.float32)
        )
        self.reset()
        return audio

    async def feed(self, frame: np.ndarray) -> tuple[VADResult, np.ndarray | None]:
        """Process one audio frame and return the completed utterance on ``speech_end``."""
        result = await self.vad.process_frame(frame)

        if result.event == EventType.SPEECH_START:
            self.reset()
            self._recording = True
            for pre_frame in result.pre_roll:
                self._append(pre_frame)
            self._append(frame)
            return result, None

        if self._recording:
            self._append(frame)
            if result.event == EventType.SPEECH_END or self._collected_samples >= self.max_samples:
                utterance = self._finalize()
                if self.vad.in_speech:
                    self.vad.reset()
                return result, utterance

        return result, None

    async def record_once(self, frames: AsyncIterator[np.ndarray]) -> np.ndarray | None:
        """Consume frames until one full utterance completes, or return ``None`` on EOF."""
        async for frame in frames:
            _, utterance = await self.feed(frame)
            if utterance is not None:
                return utterance
        return None
