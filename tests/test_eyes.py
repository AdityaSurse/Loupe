"""Tests for loupe.eyes (screen capture, vision models, video ingest/caption/index/tools)."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from PIL import Image

from loupe.events import EventBus, EventType
from loupe.eyes import (
    DEFAULT_MAX_WIDTH,
    HFVisionModel,
    OllamaVisionModel,
    TranscriptChunk,
    VideoIndex,
    caption_keyframes,
    capture_screen,
    create_vision_model,
    downscale_image,
    format_screen_timestamp,
    format_spoken_timestamp,
    ingest_video,
    is_screen_query_phrase,
    register_video_tools,
)
from loupe.tools import AuditLog, ConfirmationGate, ToolRegistry, UndoManager, WorkspaceGuard


class _FakeVisionModel:
    name = "fake-vlm"
    model = "fake-vlm"

    def __init__(self) -> None:
        self.calls: list[tuple[Path | bytes, str]] = []

    async def describe(self, image: bytes | Path, prompt: str) -> str:
        self.calls.append((image, prompt))
        label = image.name if isinstance(image, Path) else "screen"
        return f"Vision sees {label}: terminal showing pytest output"


def _make_sample_video(output_path: Path) -> Path:
    """Create a 3-second MP4 with two distinct visual scenes and an audio tone."""
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=blue:s=320x240:d=1.5",
        "-f",
        "lavfi",
        "-i",
        "color=c=red:s=320x240:d=1.5",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=3.0",
        "-filter_complex",
        "[0:v][1:v]concat=n=2:v=1:a=0[v]",
        "-map",
        "[v]",
        "-map",
        "2:a",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(output_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path


def test_timestamp_formatting_and_screen_phrases() -> None:
    assert format_spoken_timestamp(763) == "at 12 minutes 43"
    assert format_spoken_timestamp(60) == "at 1 minute"
    assert format_spoken_timestamp(45) == "at 45 seconds"
    assert format_spoken_timestamp(3665) == "at 1 hour 1 minute 5"
    assert format_screen_timestamp(763) == "12:43"
    assert format_screen_timestamp(3665) == "01:01:05"

    assert is_screen_query_phrase("look at my screen")
    assert is_screen_query_phrase("What's this error?")
    assert not is_screen_query_phrase("open README.md")


def test_downscale_and_capture_screen() -> None:
    wide = Image.new("RGB", (2560, 1440), color=(20, 30, 40))
    scaled = downscale_image(wide, max_width=DEFAULT_MAX_WIDTH)
    assert scaled.size == (1280, 720)

    raw_img = Image.new("RGB", (1920, 1080), color=(10, 20, 30)).convert("RGBA")
    bgra = raw_img.tobytes("raw", "BGRA")
    fake_shot = SimpleNamespace(size=(1920, 1080), bgra=bgra)
    fake_sct = MagicMock()
    fake_sct.monitors = [{}, {"left": 0, "top": 0, "width": 1920, "height": 1080}]
    fake_sct.grab.return_value = fake_shot
    fake_sct.__enter__.return_value = fake_sct
    fake_sct.__exit__.return_value = None

    with patch("mss.mss", return_value=fake_sct):
        png_bytes = capture_screen(max_width=1280)

    import io

    captured = Image.open(io.BytesIO(png_bytes))
    assert captured.width == 1280
    assert captured.height == 720


async def test_ollama_and_hf_vision_clients() -> None:
    sample_img = Image.new("RGB", (32, 32), color=(255, 0, 0))
    import io

    buf = io.BytesIO()
    sample_img.save(buf, format="PNG")
    img_bytes = buf.getvalue()

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "qwen2.5vl:7b"
        assert len(body["messages"][0]["images"]) == 1
        return httpx.Response(200, json={"message": {"content": "SyntaxError on line 12."}})

    ollama = OllamaVisionModel(transport=httpx.MockTransport(ollama_handler))
    assert await ollama.describe(img_bytes, "What's this error?") == "SyntaxError on line 12."

    def hf_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer hf_tok"
        body = json.loads(request.content.decode("utf-8"))
        assert body["messages"][0]["content"][1]["type"] == "image_url"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Missing colon in function header."}}]},
        )

    hf = HFVisionModel(token="hf_tok", transport=httpx.MockTransport(hf_handler))
    assert await hf.describe(img_bytes, "Explain") == "Missing colon in function header."

    assert isinstance(create_vision_model("ollama"), OllamaVisionModel)
    assert isinstance(create_vision_model("hf", hf_token="tok"), HFVisionModel)
    with pytest.raises(ValueError, match="Unknown vision provider"):
        create_vision_model("invalid")


async def test_video_pipeline_ingest_cache_caption_index_and_tools(tmp_path: Path) -> None:
    video = _make_sample_video(tmp_path / "demo.mp4")
    cache_dir = tmp_path / "cache"

    def fake_transcribe(_wav: Path, duration: float) -> list[TranscriptChunk]:
        return [
            TranscriptChunk(start=0.0, end=1.5, text="Here we discuss planner latency metrics"),
            TranscriptChunk(start=1.5, end=duration, text="Now we switch to the red benchmark"),
        ]

    # First ingest computes scenes, frames, and transcript.
    artifact = ingest_video(video, cache_dir=cache_dir, transcribe_fn=fake_transcribe)
    assert not artifact.cached
    assert len(artifact.frames) >= 2
    assert len(artifact.transcript) == 2

    # Second ingest is served instantly from per-video cache.
    cached = ingest_video(video, cache_dir=cache_dir, transcribe_fn=fake_transcribe)
    assert cached.cached
    assert cached.video_id == artifact.video_id

    # Captions are also cached per video.
    vision = _FakeVisionModel()
    caps_first = await caption_keyframes(artifact, vision)
    assert len(caps_first) == len(artifact.frames)
    call_count = len(vision.calls)
    caps_second = await caption_keyframes(artifact, vision)
    assert len(caps_second) == len(caps_first)
    assert len(vision.calls) == call_count

    # Index transcript chunks + frame captions in ChromaDB.
    index = VideoIndex(tmp_path / "chroma", artifact.video_id)
    assert index.index_video(artifact, caps_first) == len(artifact.transcript) + len(caps_first)

    bus = EventBus()

    async def auto_confirm(_prompt: str) -> None:
        await asyncio.sleep(0)
        await bus.emit(EventType.TRANSCRIPT, source="test", text="confirm")

    registry = ToolRegistry(
        workspace=WorkspaceGuard(tmp_path),
        gate=ConfirmationGate(bus=bus, speak=auto_confirm, timeout_s=1.0),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(tmp_path / "logs"),
    )
    register_video_tools(
        registry,
        artifact=artifact,
        index=index,
        vision=vision,
        clips_dir=tmp_path / "clips",
    )

    search_out = await registry.execute("search_video", {"query": "planner latency"})
    assert "planner latency" in search_out
    assert "at 0 seconds" in search_out
    assert "[00:00]" in search_out

    look_out = await registry.execute("look", {"t": 1.5, "question": "What color is the screen?"})
    assert "Vision sees" in look_out
    assert "at " in look_out

    clip_out = await registry.execute("clip", {"t1": 0.5, "t2": 1.8, "filename": "highlight"})
    assert "highlight.mp4" in clip_out
    assert (tmp_path / "clips" / "highlight.mp4").is_file()

    sum_out = await registry.execute("summarize", {"start": 0.0, "end": 3.0})
    assert "planner latency" in sum_out
    assert "benchmark" in sum_out
