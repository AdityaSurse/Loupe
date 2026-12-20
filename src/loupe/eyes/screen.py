"""Screen and front-window capture (mss, downscaled to 1280 px) plus Qwen2.5-VL queries."""

from __future__ import annotations

import base64
import io
import platform
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
from PIL import Image

from loupe.brain.providers import DEFAULT_HF_BASE_URL, DEFAULT_OLLAMA_HOST

DEFAULT_MAX_WIDTH: int = 1280
DEFAULT_OLLAMA_VLM: str = "qwen2.5vl:7b"
DEFAULT_HF_VLM: str = "Qwen/Qwen2.5-VL-7B-Instruct"

_SCREEN_QUERY_RE = re.compile(
    r"\b(?:look\s+at\s+(?:my\s+)?screen|what(?:'s|\s+is)\s+this\s+error|"
    r"check\s+(?:my\s+)?screen|read\s+(?:my\s+)?screen)\b",
    re.IGNORECASE,
)


def is_screen_query_phrase(text: str) -> bool:
    """Return True if spoken text asks Loupe to inspect the screen."""
    return bool(_SCREEN_QUERY_RE.search(text))


def downscale_image(image: Image.Image, *, max_width: int = DEFAULT_MAX_WIDTH) -> Image.Image:
    """Downscale ``image`` proportionally so its width is at most ``max_width`` pixels."""
    if image.width <= max_width:
        return image
    ratio = max_width / float(image.width)
    new_height = max(1, round(image.height * ratio))
    return image.resize((max_width, new_height), Image.Resampling.LANCZOS)


def encode_png_bytes(image: Image.Image) -> bytes:
    """Encode a PIL image as PNG bytes."""
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _macos_front_window_bounds() -> dict[str, int] | None:
    if platform.system() != "Darwin":
        return None
    script = (
        'tell application "System Events"\n'
        "set frontApp to first application process whose frontmost is true\n"
        "tell frontApp\n"
        "set winPos to position of window 1\n"
        "set winSize to size of window 1\n"
        'return (item 1 of winPos as string) & "," & (item 2 of winPos as string) & "," '
        '& (item 1 of winSize as string) & "," & (item 2 of winSize as string)\n'
        "end tell\n"
        "end tell"
    )
    try:
        proc = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode != 0:
            return None
        parts = [int(p.strip()) for p in proc.stdout.strip().split(",")]
        if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
            return None
        return {"left": parts[0], "top": parts[1], "width": parts[2], "height": parts[3]}
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def capture_screen(
    *,
    front_window: bool = False,
    monitor_index: int = 1,
    max_width: int = DEFAULT_MAX_WIDTH,
    output_path: Path | None = None,
) -> bytes:
    """Capture the primary screen (or front window) with ``mss`` and downscale to 1280 px wide."""
    import mss

    with mss.mss() as sct:
        region: dict[str, int] | None = None
        if front_window:
            region = _macos_front_window_bounds()
        if region is None:
            idx = monitor_index if monitor_index < len(sct.monitors) else 0
            region = dict(sct.monitors[idx])
        shot = sct.grab(region)
        image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    scaled = downscale_image(image, max_width=max_width)
    png_bytes = encode_png_bytes(scaled)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(png_bytes)
    return png_bytes


def _load_image_bytes(image: bytes | Path) -> bytes:
    if isinstance(image, bytes):
        return image
    img = Image.open(image).convert("RGB")
    img = downscale_image(img, max_width=DEFAULT_MAX_WIDTH)
    return encode_png_bytes(img)


class VisionModel(Protocol):
    """Common interface for local (Ollama) and hosted (Hugging Face) vision models."""

    name: str
    model: str

    async def describe(self, image: bytes | Path, prompt: str) -> str: ...


@dataclass(slots=True)
class OllamaVisionModel:
    """Local vision backend calling ``qwen2.5vl`` via Ollama's ``/api/chat``."""

    model: str = DEFAULT_OLLAMA_VLM
    host: str = DEFAULT_OLLAMA_HOST
    timeout: float = 120.0
    transport: httpx.AsyncBaseTransport | None = None
    name: str = "ollama-vlm"

    async def describe(self, image: bytes | Path, prompt: str) -> str:
        raw = _load_image_bytes(image)
        b64 = base64.b64encode(raw).decode("ascii")
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [b64],
                }
            ],
        }
        url = f"{self.host.rstrip('/')}/api/chat"
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        return str((data.get("message") or {}).get("content", "")).strip()


@dataclass(slots=True)
class HFVisionModel:
    """Hosted vision backend calling Qwen2.5-VL via Hugging Face Inference API."""

    model: str = DEFAULT_HF_VLM
    token: str | None = None
    base_url: str = DEFAULT_HF_BASE_URL
    timeout: float = 120.0
    transport: httpx.AsyncBaseTransport | None = None
    name: str = "hf-vlm"

    async def describe(self, image: bytes | Path, prompt: str) -> str:
        if not self.token:
            raise ValueError("HFVisionModel requires HF_TOKEN to be configured.")
        raw = _load_image_bytes(image)
        b64 = base64.b64encode(raw).decode("ascii")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                }
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        choices = data.get("choices") or []
        if not choices:
            return ""
        return str((choices[0].get("message") or {}).get("content", "")).strip()


def create_vision_model(
    provider: str = "ollama",
    *,
    model: str | None = None,
    ollama_host: str = DEFAULT_OLLAMA_HOST,
    hf_token: str | None = None,
) -> VisionModel:
    """Select local Ollama ``qwen2.5vl`` or hosted Hugging Face ``Qwen2.5-VL``."""
    choice = provider.lower().strip()
    if choice in ("ollama", "local", "auto"):
        return OllamaVisionModel(model=model or DEFAULT_OLLAMA_VLM, host=ollama_host)
    if choice in ("hf", "huggingface"):
        return HFVisionModel(model=model or DEFAULT_HF_VLM, token=hf_token)
    raise ValueError(f"Unknown vision provider: {provider!r} (expected 'ollama' or 'hf')")
