"""Vision-model captioning for extracted video key frames, cached per video."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from loupe.eyes.screen import VisionModel
from loupe.eyes.video.ingest import VideoArtifact

DEFAULT_CAPTION_PROMPT: str = (
    "Describe what is visible in this video frame concisely in one or two sentences. "
    "Focus on text, code, UI elements, slides, or key actions."
)


@dataclass(frozen=True, slots=True)
class FrameCaption:
    """Timestamped natural-language caption for a single scene key frame."""

    timestamp: float
    frame_path: str
    caption: str


async def caption_keyframes(
    artifact: VideoArtifact,
    vision: VisionModel,
    *,
    prompt: str = DEFAULT_CAPTION_PROMPT,
) -> list[FrameCaption]:
    """Describe every key frame in ``artifact`` with ``vision``, using cached results if present."""
    cache_file = Path(artifact.cache_dir) / "captions.json"
    if cache_file.is_file():
        raw = json.loads(cache_file.read_text(encoding="utf-8"))
        return [FrameCaption(**item) for item in raw]

    captions: list[FrameCaption] = []
    for frame in artifact.frames:
        text = await vision.describe(Path(frame.path), prompt)
        captions.append(
            FrameCaption(timestamp=frame.timestamp, frame_path=frame.path, caption=text)
        )

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(
        json.dumps([asdict(c) for c in captions], indent=2),
        encoding="utf-8",
    )
    return captions
