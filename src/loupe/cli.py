"""Command-line interface for Loupe."""

from __future__ import annotations

import ctypes.util
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import typer
from rich.table import Table

from loupe import __version__
from loupe.config import load_settings
from loupe.log import configure_logging, console

app = typer.Typer(
    name="loupe",
    help="Loupe — a voice-first, keyboard-optional AI agent.",
    no_args_is_help=True,
)


class CheckStatus(StrEnum):
    """Outcome of a single ``loupe doctor`` diagnostic check."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Result row displayed by ``loupe doctor``."""

    name: str
    status: CheckStatus
    details: str


_STATUS_STYLES: dict[CheckStatus, str] = {
    CheckStatus.PASS: "bold green",
    CheckStatus.WARN: "bold yellow",
    CheckStatus.FAIL: "bold red",
}


def _check_python() -> CheckResult:
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if (sys.version_info.major, sys.version_info.minor) >= (3, 11):
        return CheckResult("Python >= 3.11", CheckStatus.PASS, version)
    return CheckResult("Python >= 3.11", CheckStatus.FAIL, f"{version} (requires >= 3.11)")


def _check_ffmpeg() -> CheckResult:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        return CheckResult("ffmpeg", CheckStatus.FAIL, "Not found on PATH (brew install ffmpeg)")
    try:
        proc = subprocess.run(
            [ffmpeg_path, "-version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        first_line = proc.stdout.splitlines()[0] if proc.stdout else ffmpeg_path
        return CheckResult("ffmpeg", CheckStatus.PASS, first_line)
    except (OSError, subprocess.SubprocessError):
        return CheckResult("ffmpeg", CheckStatus.PASS, ffmpeg_path)


def _check_portaudio() -> CheckResult:
    lib = ctypes.util.find_library("portaudio")
    if lib:
        return CheckResult("PortAudio", CheckStatus.PASS, lib)

    for candidate in (
        Path("/opt/homebrew/lib/libportaudio.dylib"),
        Path("/usr/local/lib/libportaudio.dylib"),
    ):
        if candidate.is_file():
            return CheckResult("PortAudio", CheckStatus.PASS, str(candidate))

    return CheckResult("PortAudio", CheckStatus.FAIL, "Not found (brew install portaudio)")


def _check_mic_access() -> CheckResult:
    try:
        import sounddevice as sd  # type: ignore[import-not-found]
    except ImportError:
        return CheckResult(
            "Microphone",
            CheckStatus.WARN,
            "sounddevice not installed yet (audio I/O arrives in a later phase)",
        )

    try:
        devices = sd.query_devices()
        inputs = [dev for dev in devices if dev.get("max_input_channels", 0) > 0]
        if not inputs:
            return CheckResult("Microphone", CheckStatus.FAIL, "No input devices detected")
        default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else None
        name = inputs[0]["name"]
        if isinstance(default_in, int) and 0 <= default_in < len(devices):
            name = devices[default_in]["name"]
        return CheckResult(
            "Microphone",
            CheckStatus.PASS,
            f"{len(inputs)} input(s); default: {name}",
        )
    except Exception as exc:
        return CheckResult("Microphone", CheckStatus.FAIL, f"Mic query failed: {exc}")


def _check_ollama(ollama_host: str) -> CheckResult:
    url = f"{ollama_host.rstrip('/')}/api/tags"
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=2.0) as response:
            payload = json.loads(response.read().decode("utf-8"))
            models = payload.get("models", [])
            return CheckResult(
                "Ollama",
                CheckStatus.PASS,
                f"Running at {ollama_host} ({len(models)} model(s) loaded)",
            )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return CheckResult("Ollama", CheckStatus.FAIL, f"Unreachable at {ollama_host} ({exc})")


def run_doctor(ollama_host: str) -> list[CheckResult]:
    """Run all environment checks and return their structured results."""
    return [
        _check_python(),
        _check_ffmpeg(),
        _check_portaudio(),
        _check_mic_access(),
        _check_ollama(ollama_host),
    ]


@app.command()
def doctor() -> None:
    """Check local dependencies, audio access, and Ollama availability."""
    settings = load_settings()
    configure_logging(settings.log_level)

    results = run_doctor(settings.ollama_host)

    table = Table(title=f"Loupe Doctor (v{__version__})", show_lines=False)
    table.add_column("Check", style="bold cyan", no_wrap=True)
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Details")

    for result in results:
        style = _STATUS_STYLES[result.status]
        table.add_row(result.name, f"[{style}]{result.status}[/{style}]", result.details)

    console.print(table)

    if any(result.status == CheckStatus.FAIL for result in results):
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the installed Loupe version."""
    console.print(f"loupe-agent {__version__}")


def main() -> None:
    """Entry point for the ``loupe`` console script."""
    app()


if __name__ == "__main__":
    main()
