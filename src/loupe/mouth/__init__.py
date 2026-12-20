"""Speech synthesis and barge-in audio output for Loupe."""

from loupe.mouth.tts import (
    CODE_SCREEN_PHRASE,
    DEFAULT_VOICE,
    MacSayBackend,
    PiperTTSBackend,
    Speaker,
    TTSBackend,
    create_tts_backend,
    iter_sentences,
    sanitize_for_speech,
)

__all__ = [
    "CODE_SCREEN_PHRASE",
    "DEFAULT_VOICE",
    "MacSayBackend",
    "PiperTTSBackend",
    "Speaker",
    "TTSBackend",
    "create_tts_backend",
    "iter_sentences",
    "sanitize_for_speech",
]
