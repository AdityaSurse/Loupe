"""Video ingestion, captioning, ChromaDB indexing, and retrieval tools."""

from loupe.eyes.video.caption import DEFAULT_CAPTION_PROMPT, FrameCaption, caption_keyframes
from loupe.eyes.video.index import HashingEmbeddingFunction, VideoHit, VideoIndex
from loupe.eyes.video.ingest import (
    DEFAULT_VIDEO_CACHE_DIR,
    KeyFrame,
    TranscriptChunk,
    VideoArtifact,
    compute_video_id,
    detect_scene_timestamps,
    extract_audio_wav,
    extract_frame_at,
    format_screen_timestamp,
    format_spoken_timestamp,
    ingest_video,
    probe_duration,
)
from loupe.eyes.video.tools import cut_video_clip, register_video_tools

__all__ = [
    "DEFAULT_CAPTION_PROMPT",
    "DEFAULT_VIDEO_CACHE_DIR",
    "FrameCaption",
    "HashingEmbeddingFunction",
    "KeyFrame",
    "TranscriptChunk",
    "VideoArtifact",
    "VideoHit",
    "VideoIndex",
    "caption_keyframes",
    "compute_video_id",
    "cut_video_clip",
    "detect_scene_timestamps",
    "extract_audio_wav",
    "extract_frame_at",
    "format_screen_timestamp",
    "format_spoken_timestamp",
    "ingest_video",
    "probe_duration",
    "register_video_tools",
]
