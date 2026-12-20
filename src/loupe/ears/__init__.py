"""Audio capture, voice activity detection, and utterance recording for Loupe."""

from loupe.ears.mic import (
    CHANNELS,
    FRAME_MS,
    FRAME_SAMPLES,
    SAMPLE_RATE,
    MicStream,
    frame_dbfs,
    frame_rms,
)
from loupe.ears.recorder import UtteranceRecorder
from loupe.ears.stt import (
    DEFAULT_INITIAL_PROMPT,
    DEFAULT_STT_MODEL,
    FILLER_WORDS,
    FasterWhisperBackend,
    MLXWhisperBackend,
    SpeechToText,
    STTBackend,
    Transcript,
    create_stt_backend,
    is_apple_silicon,
    is_empty_or_filler,
    resolve_mlx_model,
)
from loupe.ears.vad import SileroVAD, SpeechProbDetector, VADResult, VoiceActivityDetector
from loupe.ears.wake import DEFAULT_WAKE_MODEL, WAKE_CHUNK_SAMPLES, WakePredictor, WakeWordDetector

__all__ = [
    "CHANNELS",
    "DEFAULT_INITIAL_PROMPT",
    "DEFAULT_STT_MODEL",
    "DEFAULT_WAKE_MODEL",
    "FILLER_WORDS",
    "FRAME_MS",
    "FRAME_SAMPLES",
    "SAMPLE_RATE",
    "WAKE_CHUNK_SAMPLES",
    "FasterWhisperBackend",
    "MLXWhisperBackend",
    "MicStream",
    "STTBackend",
    "SileroVAD",
    "SpeechProbDetector",
    "SpeechToText",
    "Transcript",
    "UtteranceRecorder",
    "VADResult",
    "VoiceActivityDetector",
    "WakePredictor",
    "WakeWordDetector",
    "create_stt_backend",
    "frame_dbfs",
    "frame_rms",
    "is_apple_silicon",
    "is_empty_or_filler",
    "resolve_mlx_model",
]
