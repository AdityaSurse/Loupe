"""Tests for v1.0.0 release metadata and the ``loupe setup`` first-run wizard."""

from __future__ import annotations

import tomllib
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from loupe import __version__
from loupe.cli import app
from loupe.setup_wizard import SetupStepResult, run_setup, save_hf_token


def test_version_and_optional_extras_are_v1() -> None:
    assert __version__ == "1.2.0"
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    assert project["version"] == "1.2.0"
    assert len(project["classifiers"]) >= 5
    extras = project["optional-dependencies"]
    assert "vision" in extras
    assert "office" in extras


def test_save_hf_token_creates_and_updates_env(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OLLAMA_HOST=http://127.0.0.1:11434\nHF_TOKEN=\n", encoding="utf-8")

    skipped = save_hf_token("   ", env_path=env_file)
    assert skipped.status == "SKIP"

    saved = save_hf_token("hf_secret_123", env_path=env_file)
    assert saved.status == "OK"
    content = env_file.read_text(encoding="utf-8")
    assert "HF_TOKEN=hf_secret_123" in content
    assert "OLLAMA_HOST=http://127.0.0.1:11434" in content


def test_run_setup_skip_downloads_and_cli_smoke(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    with patch(
        "loupe.setup_wizard.check_mic_permission",
        return_value=SetupStepResult("Microphone", "OK", "1 input"),
    ):
        results = run_setup(skip_downloads=True, hf_token="hf_tok", env_path=env_file)
        assert [r.step for r in results] == [
            "Microphone",
            "Whisper STT",
            "Piper TTS",
            "Wake word",
            "Ollama model",
            "HF_TOKEN",
        ]
        assert results[-1].status == "OK"

    runner = CliRunner()
    res = runner.invoke(app, ["setup", "--skip-downloads", "--non-interactive"])
    assert "Loupe Setup (v1.2.0)" in res.stdout
    assert "Whisper STT" in res.stdout
