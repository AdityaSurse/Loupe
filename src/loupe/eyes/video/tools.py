"""Video agent tools: search_video, look(t), clip(t1, t2), and summarize(range)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from loupe.eyes.screen import VisionModel
from loupe.eyes.video.index import VideoIndex
from loupe.eyes.video.ingest import (
    VideoArtifact,
    extract_frame_at,
    format_screen_timestamp,
    format_spoken_timestamp,
)
from loupe.tools.base import RiskLevel, ToolRegistry, tool


def cut_video_clip(video_path: Path, t1: float, t2: float, output_path: Path) -> Path:
    """Cut ``[t1, t2]`` seconds from ``video_path`` into ``output_path`` using ``ffmpeg``."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to cut video clips.")
    start = max(0.0, float(t1))
    end = max(start + 0.1, float(t2))
    duration = end - start
    output_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{start:.3f}",
            "-i",
            str(video_path),
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg clip failed: {proc.stderr.strip()}")
    return output_path


def register_video_tools(
    registry: ToolRegistry,
    *,
    artifact: VideoArtifact,
    index: VideoIndex,
    vision: VisionModel,
    clips_dir: Path | None = None,
) -> None:
    """Register ``search_video``, ``look``, ``clip``, and ``summarize`` on ``registry``."""
    video_path = Path(artifact.video_path)
    out_clips = clips_dir or (Path(artifact.cache_dir) / "clips")

    @tool(name="search_video", risk=RiskLevel.READ)
    def search_video(query: str, n_results: int = 5) -> str:
        """Search indexed transcript chunks and key-frame captions with timestamps."""
        hits = index.search(query, n_results=n_results)
        if not hits:
            return f"No matches found for {query!r}."
        lines = [
            f"[{hit.screen_timestamp}] ({hit.spoken_timestamp}, {hit.kind}) {hit.text}"
            for hit in hits
        ]
        return "\n".join(lines)

    @tool(name="look", risk=RiskLevel.READ)
    async def look(t: float, question: str = "Describe what is on screen in detail.") -> str:
        """Re-check frames around timestamp ``t`` seconds in detail using the vision model."""
        look_dir = Path(artifact.cache_dir) / "look"
        timestamps = [max(0.0, t - 1.0), max(0.0, t), max(0.0, t + 1.0)]
        descriptions: list[str] = []
        for idx, ts in enumerate(timestamps):
            if artifact.duration > 0 and ts > artifact.duration:
                continue
            frame_file = look_dir / f"look_{int(t * 10)}_{idx}.jpg"
            extract_frame_at(video_path, ts, frame_file)
            desc = await vision.describe(frame_file, question)
            descriptions.append(
                f"[{format_screen_timestamp(ts)}] ({format_spoken_timestamp(ts)}) {desc}"
            )
        return "\n".join(descriptions) if descriptions else "No frames available at that time."

    @tool(
        name="clip",
        risk=RiskLevel.WRITE,
        summarize=lambda args: (
            f"I'll cut a clip from {format_spoken_timestamp(float(args['t1']))} "
            f"to {format_spoken_timestamp(float(args['t2']))}. Confirm?"
        ),
        touched_paths=lambda _args: [],
    )
    def clip(t1: float, t2: float, filename: str | None = None) -> str:
        """Cut a video clip between ``t1`` and ``t2`` seconds using ffmpeg."""
        name = filename or f"clip_{int(t1)}_{int(t2)}.mp4"
        if not name.lower().endswith(".mp4"):
            name = f"{name}.mp4"
        out_path = out_clips / name
        cut_video_clip(video_path, t1, t2, out_path)
        return (
            f"Saved clip {out_path.name} "
            f"[{format_screen_timestamp(t1)}-{format_screen_timestamp(t2)}] "
            f"({format_spoken_timestamp(t1)})."
        )

    @tool(name="summarize", risk=RiskLevel.READ)
    def summarize(start: float = 0.0, end: float | None = None) -> str:
        """Summarize transcript chunks and visual captions within ``[start, end]`` seconds."""
        items = index.items_in_range(start=start, end=end)
        if not items:
            return "No indexed content found in that time range."
        header = (
            f"Range [{format_screen_timestamp(start)}-"
            f"{format_screen_timestamp(end if end is not None else artifact.duration)}] "
            f"({format_spoken_timestamp(start)}):"
        )
        lines = [header]
        for item in items:
            lines.append(f"- [{item.screen_timestamp}] ({item.kind}) {item.text}")
        return "\n".join(lines)

    for fn in (search_video, look, clip, summarize):
        registry.register(fn)
