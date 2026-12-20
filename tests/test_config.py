"""Tests for Loupe configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from loupe.config import load_settings


def _clear_loupe_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "HF_TOKEN",
        "OLLAMA_HOST",
        "LLM_MODEL",
        "VLM_MODEL",
        "STT_MODEL",
        "WAKE_WORD",
        "VOICE",
        "LOG_LEVEL",
    ):
        monkeypatch.delenv(key, raising=False)


def test_defaults_when_no_files_present(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_loupe_env(monkeypatch)
    settings = load_settings(
        config_path=tmp_path / "missing.toml",
        env_file=None,
    )
    assert settings.hf_token is None
    assert settings.ollama_host == "http://127.0.0.1:11434"
    assert settings.llm_model == "qwen2.5:7b"
    assert settings.vlm_model == "qwen2.5vl:7b"
    assert settings.stt_model == "small.en"
    assert settings.wake_word == "hey_jarvis"
    assert settings.wake_model_path is None
    assert settings.voice == "en_US-lessac-medium"
    assert settings.log_level == "INFO"


def test_loads_toml_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_loupe_env(monkeypatch)
    toml_file = tmp_path / "config.toml"
    toml_file.write_text(
        "\n".join(
            [
                'ollama_host = "http://localhost:11435"',
                'llm_model = "llama3.2:8b"',
                'vlm_model = "llava:13b"',
                'stt_model = "small.en"',
                'wake_word = "loupe"',
                'voice = "en_GB-alba-medium"',
                'log_level = "DEBUG"',
            ]
        ),
        encoding="utf-8",
    )

    settings = load_settings(config_path=toml_file, env_file=None)
    assert settings.ollama_host == "http://localhost:11435"
    assert settings.llm_model == "llama3.2:8b"
    assert settings.vlm_model == "llava:13b"
    assert settings.stt_model == "small.en"
    assert settings.wake_word == "loupe"
    assert settings.voice == "en_GB-alba-medium"
    assert settings.log_level == "DEBUG"


def test_dotenv_overrides_toml_and_env_overrides_dotenv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_loupe_env(monkeypatch)
    toml_file = tmp_path / "config.toml"
    toml_file.write_text(
        'llm_model = "from-toml"\nwake_word = "from-toml"\nvoice = "from-toml"\n',
        encoding="utf-8",
    )
    env_file = tmp_path / ".env"
    env_file.write_text(
        "HF_TOKEN=hf_from_dotenv\nLLM_MODEL=from-dotenv\nWAKE_WORD=from-dotenv\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_MODEL", "from-env")

    settings = load_settings(config_path=toml_file, env_file=env_file)
    assert settings.hf_token is not None
    assert settings.hf_token.get_secret_value() == "hf_from_dotenv"
    assert settings.llm_model == "from-env"
    assert settings.wake_word == "from-dotenv"
    assert settings.voice == "from-toml"


def test_empty_hf_token_becomes_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_loupe_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text("HF_TOKEN=\n", encoding="utf-8")

    settings = load_settings(config_path=tmp_path / "missing.toml", env_file=env_file)
    assert settings.hf_token is None
