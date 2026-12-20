"""First-run setup wizard for ``loupe setup``."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import httpx

from loupe.config import load_settings
from loupe.ears.stt import is_apple_silicon, resolve_mlx_model

_PIPER_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


@dataclass(frozen=True, slots=True)
class SetupStepResult:
    """Outcome of a single ``loupe setup`` step."""

    step: str
    status: str  # "OK" | "SKIP" | "WARN" | "FAIL"
    details: str


def check_mic_permission() -> SetupStepResult:
    """Verify microphone input devices are accessible through PortAudio/sounddevice."""
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        inputs = [d for d in devices if d.get("max_input_channels", 0) > 0]
        if not inputs:
            return SetupStepResult(
                "Microphone",
                "WARN",
                "No input device detected. Grant access in System Settings > Privacy > Microphone.",
            )
        return SetupStepResult("Microphone", "OK", f"{len(inputs)} input device(s) available.")
    except Exception as exc:
        return SetupStepResult(
            "Microphone",
            "FAIL",
            f"Mic check failed ({exc}). Grant access in System Settings > Privacy > Microphone.",
        )


def download_whisper_model(model: str) -> SetupStepResult:
    """Pre-download the configured Whisper model weights."""
    try:
        from huggingface_hub import snapshot_download

        repo = resolve_mlx_model(model) if is_apple_silicon() else f"Systran/faster-whisper-{model}"
        path = snapshot_download(repo_id=repo)
        return SetupStepResult("Whisper STT", "OK", f"Downloaded {repo} -> {path}")
    except Exception as exc:
        return SetupStepResult("Whisper STT", "WARN", f"Skipped download ({exc})")


def download_piper_voice(voice: str, *, models_dir: Path = Path("models")) -> SetupStepResult:
    """Download a local Piper ``.onnx`` voice model and companion JSON config."""
    models_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = models_dir / f"{voice}.onnx"
    cfg_path = models_dir / f"{voice}.onnx.json"
    if onnx_path.is_file() and cfg_path.is_file():
        return SetupStepResult("Piper TTS", "OK", f"Already present: {onnx_path}")

    parts = voice.split("-")
    if len(parts) < 3:
        return SetupStepResult(
            "Piper TTS",
            "WARN",
            f"Custom voice '{voice}'; place {voice}.onnx in {models_dir}/ manually.",
        )
    locale, speaker, quality = parts[0], parts[1], parts[2]
    lang = locale.split("_")[0]
    remote_prefix = f"{_PIPER_BASE_URL}/{lang}/{locale}/{speaker}/{quality}/{voice}"
    try:
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            for suffix, dest in ((".onnx", onnx_path), (".onnx.json", cfg_path)):
                resp = client.get(f"{remote_prefix}{suffix}")
                resp.raise_for_status()
                dest.write_bytes(resp.content)
        return SetupStepResult("Piper TTS", "OK", f"Downloaded {voice} -> {onnx_path}")
    except Exception as exc:
        return SetupStepResult(
            "Piper TTS",
            "WARN",
            f"Download failed ({exc}); Loupe will fall back to macOS 'say'.",
        )


def download_wake_word_model(wake_word: str) -> SetupStepResult:
    """Ensure openWakeWord's bundled ONNX models (e.g. ``hey_jarvis``) are downloaded."""
    try:
        from openwakeword.utils import download_models

        download_models(model_names=[wake_word])
        return SetupStepResult("Wake word", "OK", f"Ready: {wake_word}")
    except Exception as exc:
        return SetupStepResult("Wake word", "WARN", f"Could not download {wake_word} ({exc})")


def pull_ollama_model(model: str) -> SetupStepResult:
    """Pull the configured local LLM with the ``ollama`` CLI."""
    ollama = shutil.which("ollama")
    if not ollama:
        return SetupStepResult(
            "Ollama model",
            "WARN",
            "ollama CLI not found on PATH. Install from https://ollama.com.",
        )
    try:
        proc = subprocess.run(
            [ollama, "pull", model],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip()
            return SetupStepResult("Ollama model", "WARN", f"Pull failed: {detail[:120]}")
        return SetupStepResult("Ollama model", "OK", f"Pulled {model}")
    except (OSError, subprocess.SubprocessError) as exc:
        return SetupStepResult("Ollama model", "WARN", f"Pull skipped ({exc})")


def save_hf_token(token: str, *, env_path: Path = Path(".env")) -> SetupStepResult:
    """Write or update ``HF_TOKEN`` in ``.env`` without touching other entries."""
    cleaned = token.strip()
    if not cleaned:
        return SetupStepResult("HF_TOKEN", "SKIP", "Left empty (optional for local-only mode).")

    lines: list[str] = []
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updated = False
    new_lines: list[str] = []
    for line in lines:
        if line.startswith("HF_TOKEN="):
            new_lines.append(f"HF_TOKEN={cleaned}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"HF_TOKEN={cleaned}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return SetupStepResult("HF_TOKEN", "OK", f"Saved to {env_path}")


def run_setup(
    *,
    skip_downloads: bool = False,
    hf_token: str | None = None,
    env_path: Path = Path(".env"),
    models_dir: Path = Path("models"),
) -> list[SetupStepResult]:
    """Execute the full Loupe first-run setup workflow."""
    settings = load_settings()
    results = [check_mic_permission()]

    if skip_downloads:
        results.extend(
            [
                SetupStepResult("Whisper STT", "SKIP", f"Skipped ({settings.stt_model})"),
                SetupStepResult("Piper TTS", "SKIP", f"Skipped ({settings.voice})"),
                SetupStepResult("Wake word", "SKIP", f"Skipped ({settings.wake_word})"),
                SetupStepResult("Ollama model", "SKIP", f"Skipped ({settings.llm_model})"),
            ]
        )
    else:
        results.append(download_whisper_model(settings.stt_model))
        results.append(download_piper_voice(settings.voice, models_dir=models_dir))
        results.append(download_wake_word_model(settings.wake_word))
        results.append(pull_ollama_model(settings.llm_model))

    if hf_token is not None:
        results.append(save_hf_token(hf_token, env_path=env_path))

    return results
