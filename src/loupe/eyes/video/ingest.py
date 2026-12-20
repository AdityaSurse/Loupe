"""Video ingestion: ffmpeg scene detection, key frames, audio extraction, STT, and caching."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from loupe.ears.mic import SAMPLE_RATE
from loupe.ears.stt import DEFAULT_INITIAL_PROMPT, DEFAULT_STT_MODEL, STTBackend, create_stt_backend

DEFAULT_VIDEO_CACHE_DIR: Path = Path("data") / "video_cache"
_PTS_TIME_RE = re.compile(r"pts_time:([0-9.]+)")


def format_spoken_timestamp(seconds: float) -> str:
    """Format seconds into natural speech, e.g. ``763`` -> ``"at 12 minutes 43"``."""
    total = max(0, round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        h_word = "hour" if hours == 1 else "hours"
        m_word = "minute" if minutes == 1 else "minutes"
        if secs:
            return f"at {hours} {h_word} {minutes} {m_word} {secs}"
        return f"at {hours} {h_word} {minutes} {m_word}"
    if minutes > 0:
        m_word = "minute" if minutes == 1 else "minutes"
        return f"at {minutes} {m_word} {secs}" if secs else f"at {minutes} {m_word}"
    s_word = "second" if secs == 1 else "seconds"
    return f"at {secs} {s_word}"


def format_screen_timestamp(seconds: float) -> str:
    """Format seconds into compact clock notation, e.g. ``763`` -> ``"12:43"``."""
    total = max(0, round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


@dataclass(frozen=True, slots=True)
class KeyFrame:
    """One extracted scene key frame with its timestamp in seconds."""

    timestamp: float
    path: str


@dataclass(frozen=True, slots=True)
class TranscriptChunk:
    """One timestamped speech segment extracted from the video audio track."""

    start: float
    end: float
    text: str


@dataclass(frozen=True, slots=True)
class VideoArtifact:
    """Cached ingestion output for a single video."""

    video_id: str
    video_path: str
    duration: float
    cache_dir: str
    frames: tuple[KeyFrame, ...]
    transcript: tuple[TranscriptChunk, ...]
    cached: bool = False


def compute_video_id(video_path: Path) -> str:
    """Compute a stable cache key from video path, size, and mtime."""
    stat = video_path.stat()
    raw = f"{video_path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode()
    return hashlib.sha256(raw).hexdigest()[:16]


def _require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for video ingestion (brew install ffmpeg).")
    return ffmpeg


def probe_duration(video_path: Path) -> float:
    """Return video duration in seconds via ``ffprobe`` (0.0 if unavailable)."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    try:
        return round(float(proc.stdout.strip()), 3)
    except ValueError:
        return 0.0


def detect_scene_timestamps(
    video_path: Path,
    *,
    threshold: float = 0.3,
) -> list[float]:
    """Run ``ffmpeg`` scene detection and return sorted key-frame timestamps."""
    ffmpeg = _require_ffmpeg()
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(video_path),
            "-filter:v",
            f"select='gt(scene,{threshold})',showinfo",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    timestamps = [0.0]
    for match in _PTS_TIME_RE.finditer(proc.stderr):
        ts = round(float(match.group(1)), 3)
        if ts - timestamps[-1] >= 0.5:
            timestamps.append(ts)
    return timestamps


def extract_frame_at(
    video_path: Path,
    timestamp: float,
    output_path: Path,
    *,
    max_width: int = 1280,
) -> Path:
    """Extract a single frame at ``timestamp`` seconds, scaled to at most ``max_width`` px."""
    ffmpeg = _require_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{max(0.0, timestamp):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            f"scale='min({max_width},iw)':-2",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg frame extraction failed: {proc.stderr.strip()}")
    return output_path


def extract_audio_wav(video_path: Path, output_wav: Path) -> Path | None:
    """Extract 16 kHz mono WAV audio; return ``None`` if the video has no audio stream."""
    ffmpeg = _require_ffmpeg()
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-sample_fmt",
            "s16",
            str(output_wav),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0 or not output_wav.is_file() or output_wav.stat().st_size <= 44:
        return None
    return output_wav


def _transcribe_wav_chunks(
    wav_path: Path,
    duration: float,
    *,
    stt_backend: STTBackend | None = None,
    model: str = DEFAULT_STT_MODEL,
) -> list[TranscriptChunk]:
    import wave

    import numpy as np

    with wave.open(str(wav_path), "rb") as wf:
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    if pcm.size == 0:
        return []
    audio = pcm.astype(np.float32) / 32768.0
    backend = stt_backend or create_stt_backend(model=model)
    text, _ = backend.transcribe(audio, initial_prompt=DEFAULT_INITIAL_PROMPT)
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    end_ts = duration if duration > 0 else round(audio.size / SAMPLE_RATE, 3)
    return [TranscriptChunk(start=0.0, end=end_ts, text=cleaned)]


TranscribeFn = Callable[[Path, float], list[TranscriptChunk]]


def ingest_video(
    video_path: str | Path,
    *,
    cache_dir: str | Path | None = None,
    scene_threshold: float = 0.3,
    stt_backend: STTBackend | None = None,
    transcribe_fn: TranscribeFn | None = None,
    stt_model: str = DEFAULT_STT_MODEL,
) -> VideoArtifact:
    """Detect scenes, extract key frames and audio transcript, and cache everything per video."""
    src = Path(video_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Video not found: {src}")

    video_id = compute_video_id(src)
    base_cache = Path(cache_dir).expanduser() if cache_dir else DEFAULT_VIDEO_CACHE_DIR
    item_dir = base_cache / video_id
    manifest_path = item_dir / "manifest.json"

    if manifest_path.is_file():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return VideoArtifact(
            video_id=data["video_id"],
            video_path=data["video_path"],
            duration=float(data["duration"]),
            cache_dir=str(item_dir),
            frames=tuple(KeyFrame(**f) for f in data["frames"]),
            transcript=tuple(TranscriptChunk(**c) for c in data["transcript"]),
            cached=True,
        )

    item_dir.mkdir(parents=True, exist_ok=True)
    duration = probe_duration(src)
    timestamps = detect_scene_timestamps(src, threshold=scene_threshold)

    frames_dir = item_dir / "frames"
    frames: list[KeyFrame] = []
    for idx, ts in enumerate(timestamps):
        out_frame = frames_dir / f"scene_{idx:04d}.jpg"
        extract_frame_at(src, ts, out_frame)
        frames.append(KeyFrame(timestamp=ts, path=str(out_frame)))

    wav_path = extract_audio_wav(src, item_dir / "audio.wav")
    transcript: list[TranscriptChunk] = []
    if wav_path is not None:
        if transcribe_fn is not None:
            transcript = transcribe_fn(wav_path, duration)
        else:
            transcript = _transcribe_wav_chunks(
                wav_path,
                duration,
                stt_backend=stt_backend,
                model=stt_model,
            )

    manifest = {
        "video_id": video_id,
        "video_path": str(src),
        "duration": duration,
        "frames": [asdict(f) for f in frames],
        "transcript": [asdict(c) for c in transcript],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return VideoArtifact(
        video_id=video_id,
        video_path=str(src),
        duration=duration,
        cache_dir=str(item_dir),
        frames=tuple(frames),
        transcript=tuple(transcript),
        cached=False,
    )
