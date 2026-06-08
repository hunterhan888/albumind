"""Configuration management for Albumind.

Loads configuration from TOML files (in order):
1. `~/.config/albumind/config.toml` (user-wide)
2. `./albumind.toml` (project-local, overrides user config)

Environment variable substitution: ${VAR_NAME} in config values.
CLI arguments override both config files.
"""

import os
import re
from pathlib import Path
from typing import Any, Optional

import pydantic
from pydantic import BaseModel, Field


class LLMProviderConfig(BaseModel):
    """Configuration for a single LLM provider."""

    api_key: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None


class LLMConfig(BaseModel):
    """LLM-related configuration."""

    default_provider: str = "qwen"
    providers: dict[str, LLMProviderConfig] = pydantic.Field(
        default_factory=dict
    )


class IndexingConfig(BaseModel):
    """Indexing-related configuration."""

    batch_size: int = 1
    db_path: str = "./albumind.db"
    prompt_template: Optional[str] = None


class SearchConfig(BaseModel):
    """Search-related configuration (DeepSeek LLM search)."""

    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-v4-flash"
    deepseek_base_url: str = "https://api.deepseek.com"


class VoiceConfig(BaseModel):
    """Voice/speech recognition configuration."""

    provider: str = "doubao"
    app_id: str = ""
    access_token: str = ""
    secret_key: str = ""
    api_url: str = "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_async"


class AppConfig(BaseModel):
    """Top-level application configuration."""

    llm: LLMConfig = pydantic.Field(default_factory=LLMConfig)
    indexing: IndexingConfig = pydantic.Field(
        default_factory=IndexingConfig
    )
    voice: VoiceConfig = pydantic.Field(default_factory=VoiceConfig)
    search: SearchConfig = pydantic.Field(default_factory=SearchConfig)


def _substitute_env_vars(value: str) -> str:
    """Replace ${VAR_NAME} with environment variable values."""

    def _replace(match: re.Match) -> str:
        var_name = match.group(1)
        return os.environ.get(var_name, match.group(0))

    return re.sub(r"\$\{(\w+)\}", _replace, value)


def _resolve_provider_api_key(
    provider_config: LLMProviderConfig, provider_name: str
) -> Optional[str]:
    """Resolve API key from config or environment variable."""
    if provider_config.api_key:
        return provider_config.api_key

    env_map = {
        "qwen": "OPENROUTER_API_KEY",
        "kimi": "MOONSHOT_API_KEY",
        "minimax": "MINIMAX_API_KEY",
        "local": None,
    }
    env_var = env_map.get(provider_name)
    if env_var:
        return os.environ.get(env_var)
    return None


def _default_providers() -> dict[str, dict[str, str]]:
    """Return default provider configurations."""
    return {
        "qwen": {
            "model": "qwen/qwen3-vl-8b-instruct",
            "base_url": "https://openrouter.ai/api/v1",
        },
        "kimi": {
            "model": "kimi-k2.6",
            "base_url": "https://api.moonshot.cn/v1",
        },
        "minimax": {
            "model": "MiniMax-VL-01",
            "base_url": "https://api.minimax.chat/v1",
        },
        "local": {
            "model": "qwen2-vl:7b",
            "base_url": "http://localhost:11434/v1",
        },
    }


def load_config(paths: Optional[list[str]] = None) -> AppConfig:
    """Load configuration from TOML files and environment.

    Args:
        paths: Optional list of TOML file paths to load.
               If None, uses defaults: ~/.config/albumind/config.toml
               and ./albumind.toml.

    Returns:
        AppConfig with merged configuration.
    """
    try:
        import tomllib  # Python >=3.11
    except ModuleNotFoundError:
        import tomli as tomllib  # Python 3.10 backport

    config = AppConfig()

    config.llm.providers = {
        name: LLMProviderConfig(**cfg)
        for name, cfg in _default_providers().items()
    }

    if paths is None:
        paths = [
            str(Path.home() / ".config" / "albumind" / "config.toml"),
            str(Path.cwd() / "albumind.toml"),
        ]

    for path in paths:
        config_path = Path(path)
        if not config_path.exists():
            continue

        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        # Merge LLM provider config
        llm_data = data.get("llm", {})
        if "default_provider" in llm_data:
            config.llm.default_provider = llm_data["default_provider"]

        providers_data = llm_data.get("providers", {})
        for name, provider_cfg in providers_data.items():
            if name in config.llm.providers:
                # Merge, env-var substitute
                for key, value in provider_cfg.items():
                    if isinstance(value, str):
                        value = _substitute_env_vars(value)
                    setattr(config.llm.providers[name], key, value)
            else:
                # New provider from config
                resolved = {
                    k: (
                        _substitute_env_vars(v)
                        if isinstance(v, str)
                        else v
                    )
                    for k, v in provider_cfg.items()
                }
                config.llm.providers[name] = LLMProviderConfig(
                    **resolved
                )

        # Merge indexing config
        indexing_data = data.get("indexing", {})
        for key, value in indexing_data.items():
            setattr(config.indexing, key, value)

        # Merge voice config
        voice_data = data.get("voice", {})
        for key, value in voice_data.items():
            if isinstance(value, str):
                value = _substitute_env_vars(value)
            setattr(config.voice, key, value)

        # Merge search config
        search_data = data.get("search", {})
        for key, value in search_data.items():
            if isinstance(value, str):
                value = _substitute_env_vars(value)
            setattr(config.search, key, value)

    # Resolve API keys from env vars as fallback for search
    if not config.search.deepseek_api_key:
        config.search.deepseek_api_key = (
            os.environ.get("DEEPSEEK_API_KEY") or ""
        )

    # Resolve API keys from env vars as fallback
    for name, provider in config.llm.providers.items():
        if not provider.api_key:
            key = _resolve_provider_api_key(provider, name)
            if key:
                provider.api_key = key

    return config
