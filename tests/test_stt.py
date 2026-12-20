"""Tests for loupe.ears.stt (backend selection, filtering, event emission, WAV fixture)."""

from __future__ import annotations

import wave
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from loupe.ears import (
    DEFAULT_INITIAL_PROMPT,
    DEFAULT_STT_MODEL,
    FRAME_SAMPLES,
    SAMPLE_RATE,
    FasterWhisperBackend,
    MLXWhisperBackend,
    SileroVAD,
    SpeechToText,
    UtteranceRecorder,
    VoiceActivityDetector,
    create_stt_backend,
    is_empty_or_filler,
    resolve_mlx_model,
)
from loupe.events import Event, EventBus, EventType

FIXTURE_WAV = Path(__file__).parent / "fixtures" / "hello_loupe.wav"


def _load_wav_frames(path: Path, frame_samples: int = FRAME_SAMPLES) -> list[np.ndarray]:
    with wave.open(str(path), "rb") as wav:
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


class _RecordingBackend:
    name = "fake-whisper"

    def __init__(self, text: str, language: str = "en") -> None:
        self.model = DEFAULT_STT_MODEL
        self.text = text
        self.language = language
        self.calls: list[tuple[np.ndarray, str, str | None]] = []

    def transcribe(
        self,
        audio: np.ndarray,
        *,
        initial_prompt: str = DEFAULT_INITIAL_PROMPT,
        language: str | None = None,
    ) -> tuple[str, str]:
        self.calls.append((audio, initial_prompt, language))
        return self.text, self.language


def test_resolve_mlx_model_maps_short_names_and_keeps_repo_ids() -> None:
    assert resolve_mlx_model("small.en") == "mlx-community/whisper-small.en-mlx"
    assert resolve_mlx_model("base") == "mlx-community/whisper-base-mlx"
    assert resolve_mlx_model("org/custom-whisper") == "org/custom-whisper"


def test_is_empty_or_filler() -> None:
    for ignored in ("", "   ", "...", "uh", "Um.", "uh, um...", "Hmm!"):
        assert is_empty_or_filler(ignored), f"Expected ignored: {ignored!r}"

    for kept in ("Hello Loupe", "uh run pytest", "Update README.md"):
        assert not is_empty_or_filler(kept), f"Expected kept: {kept!r}"


def test_initial_prompt_includes_technical_vocabulary() -> None:
    for word in ("Python", "README", "function", "PPT", "spreadsheet", "commit"):
        assert word in DEFAULT_INITIAL_PROMPT


def test_auto_backend_selection() -> None:
    with (
        patch("loupe.ears.stt.is_apple_silicon", return_value=True),
        patch("loupe.ears.stt.importlib.util.find_spec", return_value=object()),
    ):
        backend = create_stt_backend(model="small.en", backend="auto")
        assert isinstance(backend, MLXWhisperBackend)
        assert backend.mlx_model == "mlx-community/whisper-small.en-mlx"

    with patch("loupe.ears.stt.is_apple_silicon", return_value=False):
        backend = create_stt_backend(model="small.en", backend="auto")
        assert isinstance(backend, FasterWhisperBackend)
        assert backend.compute_type == "int8"

    with (
        patch("loupe.ears.stt.is_apple_silicon", return_value=True),
        patch("loupe.ears.stt.importlib.util.find_spec", return_value=None),
    ):
        backend = create_stt_backend(model="small.en", backend="auto")
        assert isinstance(backend, FasterWhisperBackend)
        assert backend.compute_type == "int8"

    with pytest.raises(ValueError, match="Unknown STT backend"):
        create_stt_backend(backend="invalid")


def test_faster_whisper_backend_uses_int8() -> None:
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (
        [SimpleNamespace(text="Hello"), SimpleNamespace(text="Loupe.")],
        SimpleNamespace(language="en"),
    )

    with patch("faster_whisper.WhisperModel", return_value=fake_model) as model_cls:
        backend = FasterWhisperBackend(model="small.en")
        text, lang = backend.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32))

    assert text == "Hello Loupe."
    assert lang == "en"
    model_cls.assert_called_once_with("small.en", device="cpu", compute_type="int8")


async def test_stt_ignores_empty_and_filler_without_emitting() -> None:
    bus = EventBus()
    emitted: list[Event] = []

    async def capture(event: Event) -> None:
        emitted.append(event)

    bus.subscribe(EventType.TRANSCRIPT, capture)

    audio = np.ones(SAMPLE_RATE, dtype=np.float32) * 0.1
    for raw in ("", "   ", "uh", "Um, uh."):
        stt = SpeechToText(backend=_RecordingBackend(raw), bus=bus)
        assert await stt.transcribe(audio) is None

    assert emitted == []


async def test_stt_publishes_transcript_event_on_fixture_wav() -> None:
    assert FIXTURE_WAV.is_file()
    frames = _load_wav_frames(FIXTURE_WAV)

    bus = EventBus()
    emitted: list[Event] = []

    async def capture(event: Event) -> None:
        emitted.append(event)

    bus.subscribe(EventType.TRANSCRIPT, capture)

    vad = VoiceActivityDetector(
        silence_ms=700,
        pre_roll_ms=300,
        bus=bus,
        detector=SileroVAD(sample_rate=SAMPLE_RATE, onnx=True),
    )
    recorder = UtteranceRecorder(vad)
    utterance = await recorder.record_once(_iter_frames(frames))
    assert utterance is not None

    fake = _RecordingBackend("Hello Loupe, run the tests.", language="en")
    stt = SpeechToText(backend=fake, bus=bus)
    transcript = await stt.transcribe(utterance)

    assert transcript is not None
    assert transcript.text == "Hello Loupe, run the tests."
    assert transcript.language == "en"
    assert transcript.duration == round(utterance.size / SAMPLE_RATE, 3)

    assert len(fake.calls) == 1
    assert fake.calls[0][1] == DEFAULT_INITIAL_PROMPT

    assert len(emitted) == 1
    event = emitted[0]
    assert event.type == EventType.TRANSCRIPT
    assert event.payload == {
        "text": "Hello Loupe, run the tests.",
        "language": "en",
        "duration": transcript.duration,
    }
