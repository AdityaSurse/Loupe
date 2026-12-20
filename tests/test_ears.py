"""Tests for loupe.ears (MicStream, VoiceActivityDetector, UtteranceRecorder)."""

from __future__ import annotations

import asyncio
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from loupe.ears import (
    FRAME_MS,
    FRAME_SAMPLES,
    SAMPLE_RATE,
    MicStream,
    SileroVAD,
    UtteranceRecorder,
    VoiceActivityDetector,
    frame_dbfs,
)
from loupe.events import Event, EventBus, EventType

FIXTURE_WAV = Path(__file__).parent / "fixtures" / "hello_loupe.wav"


def _load_wav_frames(path: Path, frame_samples: int = FRAME_SAMPLES) -> list[np.ndarray]:
    with wave.open(str(path), "rb") as wav:
        assert wav.getframerate() == SAMPLE_RATE
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)

    audio = pcm.astype(np.float32) / 32768.0
    frames: list[np.ndarray] = []
    for start in range(0, audio.size, frame_samples):
        chunk = audio[start : start + frame_samples]
        if chunk.size < frame_samples:
            chunk = np.pad(chunk, (0, frame_samples - chunk.size))
        frames.append(chunk)
    return frames


async def _iter_frames(frames: list[np.ndarray]) -> AsyncIterator[np.ndarray]:
    for frame in frames:
        yield frame


class _ScriptedDetector:
    """Deterministic speech probability detector keyed by chunk mean amplitude."""

    window_samples = FRAME_SAMPLES

    def __init__(self, speech_level: float = 0.5) -> None:
        self.speech_level = speech_level
        self.reset_calls = 0

    def __call__(self, chunk: np.ndarray) -> float:
        return 0.95 if float(np.mean(np.abs(chunk))) >= self.speech_level else 0.05

    def reset(self) -> None:
        self.reset_calls += 1


def test_audio_constants_and_dbfs() -> None:
    assert SAMPLE_RATE == 16_000
    assert FRAME_MS == 30
    assert FRAME_SAMPLES == 480
    assert frame_dbfs(np.zeros(FRAME_SAMPLES, dtype=np.float32)) == -60.0
    assert frame_dbfs(np.full(FRAME_SAMPLES, 0.5, dtype=np.float32)) > -10.0


async def test_mic_stream_enqueues_30ms_mono_frames_and_drops_oldest() -> None:
    fake_stream = MagicMock()
    fake_stream.active = True

    with patch("loupe.ears.mic.sd.InputStream", return_value=fake_stream) as input_cls:
        mic = MicStream(queue_size=2)
        await mic.start()

        kwargs = input_cls.call_args.kwargs
        assert kwargs["samplerate"] == 16_000
        assert kwargs["channels"] == 1
        assert kwargs["blocksize"] == 480
        assert kwargs["dtype"] == "float32"

        callback = kwargs["callback"]
        for val in (0.1, 0.2, 0.3):
            block = np.full((FRAME_SAMPLES, 1), val, dtype=np.float32)
            callback(block, FRAME_SAMPLES, None, 0)

        await asyncio.sleep(0)

        assert mic.dropped_frames == 1
        first = await mic.read()
        second = await mic.read()
        assert first.shape == (FRAME_SAMPLES,)
        assert first.dtype == np.float32
        assert np.allclose(first, 0.2)
        assert np.allclose(second, 0.3)

        await mic.stop()
        fake_stream.stop.assert_called_once()
        fake_stream.close.assert_called_once()


async def test_vad_preroll_and_configurable_silence_events() -> None:
    bus = EventBus()
    seen: list[Event] = []

    async def capture(event: Event) -> None:
        seen.append(event)

    bus.subscribe(EventType.SPEECH_START, capture)
    bus.subscribe(EventType.SPEECH_END, capture)

    vad = VoiceActivityDetector(
        threshold=0.5,
        silence_ms=700,
        pre_roll_ms=300,
        bus=bus,
        detector=_ScriptedDetector(),
    )

    silent = np.zeros(FRAME_SAMPLES, dtype=np.float32)
    voiced = np.full(FRAME_SAMPLES, 0.8, dtype=np.float32)

    # 12 silent frames -> pre-roll should retain only the most recent 10 (300 ms).
    for _ in range(12):
        res = await vad.process_frame(silent)
        assert res.event is None
        assert not res.is_speech

    start = await vad.process_frame(voiced)
    assert start.event == EventType.SPEECH_START
    assert start.is_speech
    assert len(start.pre_roll) == 10  # 10 * 30 ms = 300 ms

    # Brief pause (10 frames = 300 ms < 700 ms) must not end the utterance.
    for _ in range(10):
        res = await vad.process_frame(silent)
        assert res.event is None
        assert res.is_speech

    # Speech resumes -> resets silence counter.
    res = await vad.process_frame(voiced)
    assert res.event is None
    assert res.is_speech

    # 23 silent frames = 690 ms -> still speaking.
    for _ in range(23):
        res = await vad.process_frame(silent)
        assert res.event is None
        assert res.is_speech

    # 24th silent frame = 720 ms >= 700 ms -> speech_end emitted.
    end = await vad.process_frame(silent)
    assert end.event == EventType.SPEECH_END
    assert not end.is_speech

    assert [e.type for e in seen] == [EventType.SPEECH_START, EventType.SPEECH_END]


async def test_recorder_returns_utterance_with_preroll() -> None:
    bus = EventBus()
    vad = VoiceActivityDetector(
        silence_ms=150,
        pre_roll_ms=90,
        bus=bus,
        detector=_ScriptedDetector(),
    )
    recorder = UtteranceRecorder(vad)

    frames = [
        *[np.full(FRAME_SAMPLES, 0.01, dtype=np.float32) for _ in range(5)],
        *[np.full(FRAME_SAMPLES, 0.8, dtype=np.float32) for _ in range(4)],
        *[np.full(FRAME_SAMPLES, 0.0, dtype=np.float32) for _ in range(8)],
    ]

    utterance = await recorder.record_once(_iter_frames(frames))
    assert utterance is not None
    assert utterance.dtype == np.float32
    assert utterance.ndim == 1
    # 3 pre-roll frames (90 ms) + 4 voiced frames + 5 trailing silent frames (150 ms)
    expected_frames = 3 + 4 + 5
    assert utterance.size == expected_frames * FRAME_SAMPLES
    assert np.allclose(utterance[:FRAME_SAMPLES], 0.01)


async def test_silero_vad_and_recorder_on_wav_fixture() -> None:
    assert FIXTURE_WAV.is_file(), f"Missing fixture: {FIXTURE_WAV}"
    frames = _load_wav_frames(FIXTURE_WAV)

    bus = EventBus()
    events: list[EventType] = []

    async def capture(event: Event) -> None:
        events.append(event.type)

    bus.subscribe(EventType.SPEECH_START, capture)
    bus.subscribe(EventType.SPEECH_END, capture)

    vad = VoiceActivityDetector(
        threshold=0.5,
        silence_ms=700,
        pre_roll_ms=300,
        bus=bus,
        detector=SileroVAD(sample_rate=SAMPLE_RATE, onnx=True),
    )
    recorder = UtteranceRecorder(vad)

    utterance = await recorder.record_once(_iter_frames(frames))
    assert utterance is not None
    assert utterance.dtype == np.float32
    assert utterance.ndim == 1
    assert EventType.SPEECH_START in events
    assert EventType.SPEECH_END in events
    # Fixture is ~3.6 s (0.6 s silence + ~2.0 s speech + 1.0 s silence).
    duration_s = utterance.size / SAMPLE_RATE
    assert 1.5 <= duration_s <= 3.6
