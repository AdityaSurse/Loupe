"""Application configuration loaded from ~/.loupe/config.toml and .env."""

from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

DEFAULT_CONFIG_PATH: Path = Path.home() / ".loupe" / "config.toml"

_active_config_path: ContextVar[Path | None] = ContextVar("_active_config_path", default=None)


class Settings(BaseSettings):
    """Typed runtime settings for Loupe.

    Precedence (highest to lowest):
    1. Explicit constructor arguments
    2. Environment variables
    3. ``.env`` file
    4. ``~/.loupe/config.toml``
    5. Defaults defined on this class
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    hf_token: SecretStr | None = None
    ollama_host: str = "http://127.0.0.1:11434"

    llm_model: str = "qwen2.5:7b"
    vlm_model: str = "qwen2.5vl:7b"
    stt_model: str = "small.en"

    wake_word: str = "hey_jarvis"
    wake_model_path: str | None = None
    voice: str = "en_US-lessac-medium"
    log_level: str = "INFO"

    @field_validator("hf_token", "wake_model_path", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        sources: list[PydanticBaseSettingsSource] = [
            init_settings,
            env_settings,
            dotenv_settings,
        ]
        toml_path = _active_config_path.get() or DEFAULT_CONFIG_PATH
        if toml_path.is_file():
            sources.append(TomlConfigSettingsSource(settings_cls, toml_file=toml_path))
        sources.append(file_secret_settings)
        return tuple(sources)


def load_settings(
    config_path: Path | None = None,
    env_file: Path | str | None = ".env",
) -> Settings:
    """Load Loupe settings from a TOML config file and optional ``.env`` file."""
    token = _active_config_path.set(config_path)
    try:
        return Settings(_env_file=env_file)  # type: ignore[call-arg]
    finally:
        _active_config_path.reset(token)
