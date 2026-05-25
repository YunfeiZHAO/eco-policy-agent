"""Centralized LLM model creation utilities."""

from __future__ import annotations

from typing import Any

from camel.models import ModelFactory
from camel.types import ModelPlatformType

from schema_to_workforce.utils.provider_registry import get_provider_registry


PLATFORM_MAP: dict[str, ModelPlatformType] = {
    "openai": ModelPlatformType.OPENAI,
    "anthropic": ModelPlatformType.ANTHROPIC,
    "minimax": ModelPlatformType.MINIMAX,
    "gemini": ModelPlatformType.GEMINI,
    "zhipu": ModelPlatformType.ZHIPU,
    "deepseek": ModelPlatformType.DEEPSEEK,
    "qwen": ModelPlatformType.QWEN,
    "openai_compat": ModelPlatformType.OPENAI_COMPATIBLE_MODEL,
}

_PROVIDER_PRIORITY = ["minimax", "openai", "anthropic", "mimo", "zhipu", "google", "deepseek", "qwen"]


def get_default_model_key() -> str | None:
    """Return the first model key from the first configured provider."""
    registry = get_provider_registry()
    for name in _PROVIDER_PRIORITY:
        provider = registry.get_provider(name)
        if provider and provider.is_configured() and provider.models:
            return next(iter(provider.models.keys()))
    return None


def create_model(model_key: str | None = None) -> Any:
    """Create a CamelAI model from a provider registry model key.

    Args:
        model_key: A key from the provider registry models dict
                   (e.g. "GPT_4O", "claude-sonnet-4-6", "MiniMax-M2.7").
                   If None, auto-detects the first configured provider.
    """
    registry = get_provider_registry()

    if not model_key:
        model_key = get_default_model_key()

    if not model_key:
        raise ValueError("No model configured. Set at least one provider API key.")

    provider = registry.get_model_provider(model_key)
    if not provider:
        raise ValueError(f"Unknown model key: {model_key!r}. Check provider registry.")

    platform = PLATFORM_MAP.get(provider.platform)
    if not platform:
        raise ValueError(f"Unknown platform: {provider.platform!r}")

    api_key = provider.get_api_key()
    if not api_key:
        raise ValueError(
            f"No API key for {provider.display_name}. Set {provider.api_key_env}."
        )

    base_url = provider.get_base_url()

    kwargs: dict[str, Any] = {
        "model_platform": platform,
        "model_type": model_key,  # ModelFactory accepts raw API ID strings directly
        "api_key": api_key,
    }
    if base_url:
        kwargs["url"] = base_url

    # hard coded model-specific config for max tokens — ideally this would be more dynamic/configurable
    if provider.platform == "anthropic" and model_key.startswith("claude-haiku"):
        kwargs["model_config_dict"] = {"max_tokens": 16384}

    return ModelFactory.create(**kwargs)
