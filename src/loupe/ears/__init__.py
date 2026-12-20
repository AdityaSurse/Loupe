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

__all__ = [
    "CHANNELS",
    "DEFAULT_INITIAL_PROMPT",
    "DEFAULT_STT_MODEL",
    "FILLER_WORDS",
    "FRAME_MS",
    "FRAME_SAMPLES",
    "SAMPLE_RATE",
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
    "create_stt_backend",
    "frame_dbfs",
    "frame_rms",
    "is_apple_silicon",
    "is_empty_or_filler",
    "resolve_mlx_model",
]
