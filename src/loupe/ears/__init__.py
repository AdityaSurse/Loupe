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
from loupe.ears.vad import SileroVAD, SpeechProbDetector, VADResult, VoiceActivityDetector

__all__ = [
    "CHANNELS",
    "FRAME_MS",
    "FRAME_SAMPLES",
    "SAMPLE_RATE",
    "MicStream",
    "SileroVAD",
    "SpeechProbDetector",
    "UtteranceRecorder",
    "VADResult",
    "VoiceActivityDetector",
    "frame_dbfs",
    "frame_rms",
]
