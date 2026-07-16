"""Configuration management for Albumind.

Loads configuration from TOML files (in order):
1. `~/.config/albumind/config.toml` (user-wide)
2. `./albumind.toml` (project-local, overrides user config)

Environment variable substitution: ${VAR_NAME} in config values.
"""

import os
import re
from pathlib import Path
from typing import Optional

import pydantic
from pydantic import BaseModel


class IndexingConfig(BaseModel):
    """Indexing-related configuration."""

    db_path: str = "./albumind.db"
    photos_dir: str = "./test_photos"


class LLMProviderConfig(BaseModel):
    """Single LLM provider configuration."""

    api_key: str = ""
    model: str = ""
    base_url: str = ""


class LLMConfig(BaseModel):
    """LLM configuration for photo annotation."""

    default_provider: str = ""
    providers: dict[str, LLMProviderConfig] = pydantic.Field(default_factory=dict)


class SearchConfig(BaseModel):
    """Search configuration (DeepSeek LLM search)."""

    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-v4-flash"
    deepseek_base_url: str = "https://api.deepseek.com"


class AppConfig(BaseModel):
    """Top-level application configuration."""

    indexing: IndexingConfig = pydantic.Field(default_factory=IndexingConfig)
    llm: LLMConfig = pydantic.Field(default_factory=LLMConfig)
    search: SearchConfig = pydantic.Field(default_factory=SearchConfig)


def _substitute_env_vars(value: str) -> str:
    """Replace ${VAR_NAME} with environment variable values."""

    def _replace(match: re.Match) -> str:
        var_name = match.group(1)
        return os.environ.get(var_name, match.group(0))

    return re.sub(r"\$\{(\\w+)\}", _replace, value)


def load_config(paths: Optional[list[str]] = None) -> AppConfig:
    """Load configuration from TOML files and environment."""

    try:
        import tomllib  # Python >=3.11
    except ModuleNotFoundError:
        import tomli as tomllib

    config = AppConfig()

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

        # Merge indexing config
        for key, value in data.get("indexing", {}).items():
            if hasattr(config.indexing, key):
                setattr(config.indexing, key, value)

        # Merge LLM config
        llm_data = data.get("llm", {})
        if llm_data:
            config.llm.default_provider = llm_data.get(
                "default_provider", config.llm.default_provider
            )
            for prov_name, prov_data in llm_data.get("providers", {}).items():
                prov = LLMProviderConfig()
                for pk, pv in prov_data.items():
                    if hasattr(prov, pk):
                        if isinstance(pv, str):
                            pv = _substitute_env_vars(pv)
                        setattr(prov, pk, pv)
                config.llm.providers[prov_name] = prov

        # Merge search config
        for key, value in data.get("search", {}).items():
            if hasattr(config.search, key):
                if isinstance(value, str):
                    value = _substitute_env_vars(value)
                setattr(config.search, key, value)

    # Resolve DeepSeek API key from env var fallback
    if not config.search.deepseek_api_key:
        config.search.deepseek_api_key = os.environ.get("DEEPSEEK_API_KEY") or ""

    return config
