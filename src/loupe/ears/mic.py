"""Microphone audio capture streaming 16 kHz mono 30 ms frames into an asyncio queue."""

from __future__ import annotations

import asyncio
import math
from collections.abc import AsyncIterator
from types import TracebackType
from typing import Any

import numpy as np
import sounddevice as sd

from loupe.log import get_logger

logger = get_logger(__name__)

SAMPLE_RATE: int = 16_000
CHANNELS: int = 1
FRAME_MS: int = 30
FRAME_SAMPLES: int = SAMPLE_RATE * FRAME_MS // 1000  # 480 samples at 16 kHz


def frame_rms(frame: np.ndarray) -> float:
    """Return the root-mean-square amplitude of a float audio frame."""
    if frame.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(frame, dtype=np.float32))))


def frame_dbfs(frame: np.ndarray, floor_db: float = -60.0) -> float:
    """Return the level of a float audio frame in dBFS, clamped to ``floor_db``."""
    rms = frame_rms(frame)
    if rms <= 0.0:
        return floor_db
    return max(floor_db, 20.0 * math.log10(rms))


class MicStream:
    """Streams mono float32 frames from the default microphone via ``sounddevice``."""

    def __init__(
        self,
        *,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = FRAME_MS,
        device: int | str | None = None,
        queue_size: int = 200,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.frame_samples = sample_rate * frame_ms // 1000
        self.device = device
        self.queue: asyncio.Queue[np.ndarray] = asyncio.Queue(maxsize=queue_size)

        self._loop: asyncio.AbstractEventLoop | None = None
        self._stream: sd.InputStream | None = None
        self._dropped_frames: int = 0

    @property
    def dropped_frames(self) -> int:
        """Number of oldest frames discarded because the consumer queue was full."""
        return self._dropped_frames

    @property
    def is_running(self) -> bool:
        """Return whether the underlying PortAudio input stream is active."""
        return self._stream is not None and bool(self._stream.active)

    def _enqueue(self, frame: np.ndarray) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
                self._dropped_frames += 1
            except asyncio.QueueEmpty:
                pass
        try:
            self.queue.put_nowait(frame)
        except asyncio.QueueFull:
            self._dropped_frames += 1

    def _callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: Any,
        status: sd.CallbackFlags,
    ) -> None:
        if status:
            logger.warning("Audio input status: %s", status)
        if self._loop is None or frames <= 0:
            return
        mono = np.array(indata[:, 0], dtype=np.float32, copy=True)
        self._loop.call_soon_threadsafe(self._enqueue, mono)

    async def start(self) -> None:
        """Open and start the microphone input stream."""
        if self._stream is not None:
            return
        self._loop = asyncio.get_running_loop()
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=CHANNELS,
            dtype="float32",
            blocksize=self.frame_samples,
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()
        logger.debug(
            "MicStream started (%d Hz, mono, %d ms / %d samples per frame)",
            self.sample_rate,
            self.frame_ms,
            self.frame_samples,
        )

    async def stop(self) -> None:
        """Stop and close the microphone input stream."""
        if self._stream is None:
            return
        try:
            self._stream.stop()
            self._stream.close()
        finally:
            self._stream = None
            self._loop = None
            logger.debug("MicStream stopped (dropped=%d)", self._dropped_frames)

    async def read(self) -> np.ndarray:
        """Wait for and return the next mono float32 audio frame."""
        return await self.queue.get()

    async def __aenter__(self) -> MicStream:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.stop()

    def __aiter__(self) -> AsyncIterator[np.ndarray]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[np.ndarray]:
        while self._stream is not None:
            yield await self.read()
