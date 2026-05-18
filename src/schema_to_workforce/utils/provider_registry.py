"""
Provider registry for managing multiple LLM providers.

Each provider has:
- name: Unique identifier (e.g., "openai", "mimo")
- display_name: Human-readable name
- platform: CamelAI ModelPlatformType (or "custom")
- api_key_env: Environment variable name for API key
- base_url_env: Environment variable name for base URL (optional)
- default_base_url: Default base URL if not set in env
- models: dict of {model_key: display_label}
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


# ── Preset Providers (CamelAI-compatible + Custom) ────────────────────────────
#
# Platform mapping to CamelAI ModelPlatformType:
#   "openai"         → ModelPlatformType.OPENAI
#   "anthropic"      → ModelPlatformType.ANTHROPIC
#   "minimax"        → ModelPlatformType.MINIMAX (official CamelAI support)
#   "gemini"         → ModelPlatformType.GEMINI
#   "zhipu"          → ModelPlatformType.ZHIPU
#   "deepseek"       → ModelPlatformType.DEEPSEEK (official CamelAI support)
#   "qwen"           → ModelPlatformType.QWEN (official CamelAI support)
#   "openai_compat"  → ModelPlatformType.OPENAI_COMPATIBLE_MODEL (custom endpoints)
#
# Model names match CamelAI's ModelType enum for official support.
# Custom providers (like mimo) use raw strings with openai_compat.

PRESET_PROVIDERS: list[dict[str, Any]] = [
    {
        "name": "openai",
        "display_name": "OpenAI",
        "platform": "openai",
        "api_key_env": "OPENAI_API_KEY",
        "base_url_env": "OPENAI_BASE_URL",
        "default_base_url": None,
        "models": {
            "GPT_4O": "GPT-4o",
            "GPT_4O_MINI": "GPT-4o Mini",
            "GPT_4_TURBO": "GPT-4 Turbo",
            "GPT_3_5_TURBO": "GPT-3.5 Turbo",
            "O1": "o1",
            "O1_MINI": "o1-mini",
            "O1_PREVIEW": "o1-preview",
            "O3_MINI": "o3-mini",
        },
    },
    {
        "name": "minimax",
        "display_name": "MiniMax",
        "platform": "openai_compat",  # Use OpenAI-compatible endpoint for correct URL/model format
        "api_key_env": "MINIMAX_API_KEY",
        "base_url_env": "MINIMAX_API_BASE_URL",
        "default_base_url": "https://api.minimax.io/v1",
        "models": {
            "MiniMax-M2.7": "M2.7",
            "MiniMax-M2.5": "M2.5",
            "MiniMax-M2.1": "M2.1",
            "MiniMax-M2.7-highspeed": "M2.7 HighSpeed",
            "MiniMax-M2.5-highspeed": "M2.5 HighSpeed",
        },
    },
    {
        "name": "mimo",
        "display_name": "MiMo (Xiaomi)",
        "platform": "openai_compat",  # Custom OpenAI-compatible endpoint
        "api_key_env": "MIMO_API_KEY",
        "base_url_env": "MIMO_BASE_URL",
        "default_base_url": "https://api.xiaomimimo.com/v1",
        "models": {
            "mimo-v2.5": "MiMo v2.5",
            "mimo-v2.5-flash": "MiMo v2.5 Flash",
        },
    },
    {
        "name": "google",
        "display_name": "Google",
        "platform": "gemini",
        "api_key_env": "GOOGLE_API_KEY",
        "base_url_env": None,
        "default_base_url": None,
        "models": {
            "GEMINI_2_0_FLASH": "Gemini 2.0 Flash",
            "GEMINI_1_5_FLASH": "Gemini 1.5 Flash",
            "GEMINI_1_5_PRO": "Gemini 1.5 Pro",
        },
    },
    {
        "name": "zhipu",
        "display_name": "Zhipu (GLM)",
        "platform": "zhipu",
        "api_key_env": "ZHIPU_API_KEY",
        "base_url_env": "ZHIPU_BASE_URL",
        "default_base_url": None,
        "models": {
            "GLM_4_AIR": "GLM-4 Air",
            "GLM_4_FLASH": "GLM-4 Flash",
            "GLM_4": "GLM-4",
            "GLM_4V": "GLM-4V",
        },
    },
    {
        "name": "deepseek",
        "display_name": "DeepSeek",
        "platform": "deepseek",  # Official CamelAI support
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_BASE_URL",
        "default_base_url": "https://api.deepseek.com/v1",
        "models": {
            "DEEPSEEK_R1": "DeepSeek R1",
            "deepseek-chat": "DeepSeek Chat",  # OpenAI-compatible fallback
            "deepseek-coder": "DeepSeek Coder",
            "deepseek-reasoner": "DeepSeek Reasoner",
        },
    },
    {
        "name": "qwen",
        "display_name": "Qwen (Alibaba)",
        "platform": "qwen",  # Official CamelAI support
        "api_key_env": "QWEN_API_KEY",
        "base_url_env": "QWEN_BASE_URL",
        "default_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": {
            "QWEN_PLUS": "Qwen Plus",
            "QWEN_MAX": "Qwen Max",
            "QWEN_TURBO": "Qwen Turbo",
            "QWEN_LONG": "Qwen Long",
            "QWEN3_235B_A22B": "Qwen3 235B",
            "QWEN_2_5_72B": "Qwen 2.5 72B",
        },
    },
]


@dataclass
class ProviderConfig:
    """Configuration for a single provider."""
    name: str
    display_name: str
    platform: str  # CamelAI platform or "custom"
    api_key_env: str
    base_url_env: str | None = None
    default_base_url: str | None = None
    models: dict[str, str] = field(default_factory=dict)
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProviderConfig":
        return cls(**data)

    def get_api_key(self) -> str | None:
        """Get API key from environment."""
        return os.getenv(self.api_key_env)

    def get_base_url(self) -> str | None:
        """Get base URL from environment or default."""
        env_url = os.getenv(self.base_url_env) if self.base_url_env else None
        return env_url or self.default_base_url

    def is_configured(self) -> bool:
        """Check if provider has API key configured."""
        return bool(self.get_api_key())


class ProviderRegistry:
    """
    Registry for managing LLM providers.

    Providers are stored in: data/providers.json
    """

    def __init__(self, base_path: str = "data"):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.base_path / "providers.json"
        self.providers: dict[str, ProviderConfig] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        """Load provider registry from disk, merging with presets."""
        # Start with presets
        self.providers = {
            p["name"]: ProviderConfig(**p)
            for p in PRESET_PROVIDERS
        }

        # Override/save presets to disk
        self._save_registry()

    def _save_registry(self) -> None:
        """Save provider registry to disk."""
        data = {
            name: config.to_dict()
            for name, config in self.providers.items()
        }
        with open(self.registry_path, "w") as f:
            json.dump(data, f, indent=2)

    def list_providers(self) -> list[ProviderConfig]:
        """List all providers."""
        return list(self.providers.values())

    def get_provider(self, name: str) -> ProviderConfig | None:
        """Get a provider by name."""
        return self.providers.get(name)

    def update_provider(self, name: str, **kwargs) -> ProviderConfig | None:
        """Update provider configuration."""
        if name not in self.providers:
            return None

        config = self.providers[name]
        for key, value in kwargs.items():
            if hasattr(config, key):
                setattr(config, key, value)

        self._save_registry()
        return config

    def add_provider(self, config: ProviderConfig) -> ProviderConfig:
        """Add a new custom provider."""
        self.providers[config.name] = config
        self._save_registry()
        return config

    def remove_provider(self, name: str) -> bool:
        """Remove a custom provider (presets cannot be removed)."""
        preset_names = {p["name"] for p in PRESET_PROVIDERS}
        if name in preset_names:
            return False  # Cannot remove presets

        if name in self.providers:
            del self.providers[name]
            self._save_registry()
            return True
        return False

    def get_model_provider(self, model_key: str) -> ProviderConfig | None:
        """Find which provider has a specific model."""
        for config in self.providers.values():
            if model_key in config.models:
                return config
        return None

    def get_all_model_options(self) -> dict[str, dict[str, str]]:
        """
        Get all models grouped by provider for frontend dropdown.

        Returns:
            {provider_name: {model_key: label}}
        """
        result = {}
        for name, config in self.providers.items():
            if config.enabled and config.models:
                result[name] = config.models
        return result


# Global instance
_registry: ProviderRegistry | None = None


def get_provider_registry() -> ProviderRegistry:
    """Get or create the global provider registry."""
    global _registry
    if _registry is None:
        _registry = ProviderRegistry()
    return _registry
