"""Application configuration.

Supports YAML config file + env variable overrides (TTS_ prefix).
Priority: env vars > YAML file > defaults.
"""

from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

# Default config path, can be overridden via TTS_CONFIG_PATH env var.
_DEFAULT_CONFIG_PATH = Path("/etc/tts-server/config.yml")


class TokenConfig(BaseModel):
    """Single API token with rate limits."""

    key: str
    name: str = ""
    requests_per_minute: int = Field(default=0, description="0 = unlimited")
    chars_per_hour: int = Field(default=0, description="0 = unlimited")


class AuthConfig(BaseModel):
    """Authentication and rate-limiting settings."""

    enabled: bool = False
    tokens: list[TokenConfig] = Field(default_factory=list)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TTS_",
        env_nested_delimiter="__",
        yaml_file_encoding="utf-8",
    )

    # Path to YAML config file (set via TTS_CONFIG_PATH env var).
    config_path: str = str(_DEFAULT_CONFIG_PATH)

    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 1

    # Comma-separated list of model IDs to preload at startup.
    preload_models: str = Field(default="v5_ru")

    # Directory where .pt model files are cached.
    models_dir: str = "/models"

    # Default sample rate for TTS output.
    default_sample_rate: int = 48000

    # Number of CPU threads for torch inference.
    torch_threads: int = 4

    # Max concurrent TTS synthesis requests (0 = unlimited).
    max_concurrent: int = 2

    # Default response format.
    default_response_format: str = "opus"

    # Job result TTL in hours (0 = keep forever).
    job_ttl_hours: float = 1.0

    # Auth / rate limiting.
    auth: AuthConfig = AuthConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # env vars > YAML > defaults
        yaml_path = _resolve_yaml_path()
        yaml_source = YamlConfigSettingsSource(settings_cls, yaml_file=yaml_path)
        return (init_settings, env_settings, yaml_source)


def _resolve_yaml_path() -> Path | None:
    """Find YAML config file path.

    Check TTS_CONFIG_PATH env var first, then default location.
    Returns None if no config file exists (all defaults used).
    """
    import os

    env_path = os.environ.get("TTS_CONFIG_PATH")
    if env_path:
        p = Path(env_path)
        if p.is_file():
            return p
        return None

    if _DEFAULT_CONFIG_PATH.is_file():
        return _DEFAULT_CONFIG_PATH
    return None


settings = Settings()
