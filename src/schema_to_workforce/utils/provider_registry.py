"""
Provider registry for managing multiple LLM providers.

Each provider has:
- name: Unique identifier (e.g., "openai", "mimo")
- display_name: Human-readable name
- platform: CamelAI ModelPlatformType string
- api_key_env: Environment variable name for API key
- base_url_env: Environment variable name for base URL (optional, set in .env)
- models: dict of {model_key: display_label}
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

QWEN_DEFAULT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"


# ── Preset Providers (CamelAI-compatible + Custom) ────────────────────────────
#
# Platform mapping to CamelAI ModelPlatformType:
#   "openai"         → ModelPlatformType.OPENAI
#   "anthropic"      → ModelPlatformType.ANTHROPIC
#   "minimax"        → ModelPlatformType.MINIMAX
#   "gemini"         → ModelPlatformType.GEMINI
#   "zhipu"          → ModelPlatformType.ZHIPU
#   "deepseek"       → ModelPlatformType.DEEPSEEK
#   "qwen"           → ModelPlatformType.QWEN
#   "openai_compat"  → ModelPlatformType.OPENAI_COMPATIBLE_MODEL (custom endpoints)
#
# Model keys are actual API model ID strings (= CamelAI ModelType values).
# Base URLs are configured via base_url_env in .env — see .env.example.

PRESET_PROVIDERS: list[dict[str, Any]] = [
    {
        "name": "openai",
        "display_name": "OpenAI",
        "platform": "openai",
        "api_key_env": "OPENAI_API_KEY",
        "base_url_env": "OPENAI_BASE_URL",
        "models": {
            "gpt-5": "GPT-5",
            "gpt-5-mini": "GPT-5 Mini",
            "gpt-5-nano": "GPT-5 Nano",
            "gpt-4.1": "GPT-4.1",
            "gpt-4.1-mini-2025-04-14": "GPT-4.1 Mini",
            "gpt-4.1-nano-2025-04-14": "GPT-4.1 Nano",
            "gpt-4o": "GPT-4o",
            "gpt-4o-mini": "GPT-4o Mini",
            "o4-mini": "o4-mini",
            "o3-pro": "o3-pro",
            "o3": "o3",
            "o3-mini": "o3-mini",
        },
    },
    {
        "name": "anthropic",
        "display_name": "Anthropic",
        "platform": "anthropic",
        "api_key_env": "ANTHROPIC_API_KEY",
        "base_url_env": "ANTHROPIC_BASE_URL",
        "models": {
            "claude-opus-4-6": "Claude Opus 4.6",
            "claude-opus-4-1-20250805": "Claude Opus 4.1",
            "claude-opus-4-5": "Claude Opus 4.5",
            "claude-sonnet-4-5": "Claude Sonnet 4.5",
            "claude-sonnet-4-20250514": "Claude Sonnet 4",
            "claude-haiku-4-5-20251001": "Claude Haiku 4.5",
        },
    },
    {
        "name": "minimax",
        "display_name": "MiniMax",
        "platform": "openai_compat",
        "api_key_env": "MINIMAX_API_KEY",
        "base_url_env": "MINIMAX_API_BASE_URL",
        # Raw API IDs — no ModelType enum entry, raw string passed to ModelFactory
        "models": {
            "MiniMax-M2.7": "M2.7",
            "MiniMax-M2.5": "M2.5",
            "MiniMax-M2.7-highspeed": "M2.7 HighSpeed",
        },
    },
    {
        "name": "mimo",
        "display_name": "MiMo (Xiaomi)",
        "platform": "openai_compat",
        "api_key_env": "MIMO_API_KEY",
        "base_url_env": "MIMO_BASE_URL",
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
        "base_url_env": "GOOGLE_BASE_URL",
        "models": {
            "gemini-3.1-pro-preview": "Gemini 3.1 Pro",
            "gemini-3.1-flash-lite-preview": "Gemini 3.1 Flash Lite",
            "gemini-3-pro-preview": "Gemini 3 Pro",
            "gemini-3-flash-preview": "Gemini 3 Flash",
            "gemini-2.5-pro": "Gemini 2.5 Pro",
            "gemini-2.5-flash": "Gemini 2.5 Flash",
            "gemini-2.0-flash": "Gemini 2.0 Flash",
        },
    },
    {
        "name": "zhipu",
        "display_name": "Zhipu (GLM)",
        "platform": "zhipu",
        "api_key_env": "ZHIPU_API_KEY",
        "base_url_env": "ZHIPU_BASE_URL",
        "models": {
            "glm-5": "GLM-5",
            "glm-4.7": "GLM-4.7",
            "glm-4.7-flashx": "GLM-4.7 FlashX",
            "glm-4.7-flash": "GLM-4.7 Flash",
            "glm-4.6": "GLM-4.6",
            "glm-4.5-air": "GLM-4.5 Air",
            "glm-4.5-flash": "GLM-4.5 Flash",
        },
    },
    {
        "name": "deepseek",
        "display_name": "DeepSeek",
        "platform": "deepseek",
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_BASE_URL",
        "models": {
            "deepseek-chat": "DeepSeek-V3",
            "deepseek-reasoner": "DeepSeek-R1 Reasoner",
        },
    },
    {
        "name": "qwen",
        "display_name": "Qwen (Alibaba)",
        "platform": "qwen",
        "api_key_env": "QWEN_API_KEY",
        "base_url_env": "QWEN_BASE_URL",
        "models": {
            "qwen3.6-27b": "Qwen3.6 27B",
            "qwen3-coder-plus": "Qwen3 Coder Plus",
            "qwq-plus": "QwQ Plus",
            "qwen-max": "Qwen Max",
            "qwen-plus-latest": "Qwen Plus Latest",
            "qwen-turbo-latest": "Qwen Turbo Latest",
        },
    },
]


@dataclass
class ProviderConfig:
    """Configuration for a single provider."""
    name: str
    display_name: str
    platform: str
    api_key_env: str
    base_url_env: str | None = None
    models: dict[str, str] = field(default_factory=dict)
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProviderConfig":
        return cls(**data)

    def get_api_key(self) -> str | None:
        return os.getenv(self.api_key_env)

    def get_base_url(self) -> str | None:
        configured = os.getenv(self.base_url_env) if self.base_url_env else None
        if self.name == "qwen":
            return configured or QWEN_DEFAULT_BASE_URL
        return configured

    def is_configured(self) -> bool:
        return bool(self.get_api_key())


class ProviderRegistry:
    """Registry for managing LLM providers. Persisted to data/providers.json."""

    def __init__(self, base_path: str = "data"):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.base_path / "providers.json"
        self.providers: dict[str, ProviderConfig] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        self.providers = {p["name"]: ProviderConfig(**p) for p in PRESET_PROVIDERS}
        self._save_registry()

    def _save_registry(self) -> None:
        data = {name: config.to_dict() for name, config in self.providers.items()}
        with open(self.registry_path, "w") as f:
            json.dump(data, f, indent=2)

    def list_providers(self) -> list[ProviderConfig]:
        return list(self.providers.values())

    def get_provider(self, name: str) -> ProviderConfig | None:
        return self.providers.get(name)

    def update_provider(self, name: str, **kwargs) -> ProviderConfig | None:
        if name not in self.providers:
            return None
        config = self.providers[name]
        for key, value in kwargs.items():
            if hasattr(config, key):
                setattr(config, key, value)
        self._save_registry()
        return config

    def add_provider(self, config: ProviderConfig) -> ProviderConfig:
        self.providers[config.name] = config
        self._save_registry()
        return config

    def remove_provider(self, name: str) -> bool:
        """Remove a custom provider (presets cannot be removed)."""
        preset_names = {p["name"] for p in PRESET_PROVIDERS}
        if name in preset_names:
            return False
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
        """Get all models grouped by provider for frontend dropdown."""
        return {
            name: config.models
            for name, config in self.providers.items()
            if config.enabled and config.models
        }

    def get_configured_model_options(self) -> dict[str, dict[str, str]]:
        """Get models for providers that have an API key configured."""
        return {
            name: config.models
            for name, config in self.providers.items()
            if config.enabled and config.models and config.is_configured()
        }

# Global instance
_registry: ProviderRegistry | None = None


def get_provider_registry() -> ProviderRegistry:
    """Get or create the global provider registry."""
    global _registry
    if _registry is None:
        _registry = ProviderRegistry()
    return _registry
