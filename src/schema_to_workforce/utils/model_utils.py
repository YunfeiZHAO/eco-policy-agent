"""Centralized LLM model detection and creation utilities."""

from __future__ import annotations

import logging
import os
from typing import Any

from camel.models import ModelFactory
from camel.types import ModelPlatformType, ModelType

from schema_to_workforce.utils.provider_registry import get_provider_registry, ProviderConfig

logger = logging.getLogger(__name__)


# Platform string to CamelAI ModelPlatformType mapping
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


def detect_platform_and_key() -> tuple[ModelPlatformType | None, ModelType | None, str | None, str | None]:
    """Detect the best available LLM platform, model type, API key, and base URL.

    Uses provider registry to find the first configured provider.
    """
    try:
        registry = get_provider_registry()
    except Exception as exc:
        logger.error("Failed to initialize provider registry: %s", exc)
        return None, None, None, None

    # Check providers in priority order
    priority = ["minimax", "openai", "mimo", "zhipu", "google", "deepseek", "qwen"]

    for provider_name in priority:
        try:
            provider = registry.get_provider(provider_name)
        except Exception as exc:
            logger.warning("Error checking provider %s: %s", provider_name, exc)
            continue
        if provider and provider.is_configured():
            platform = PLATFORM_MAP.get(provider.platform)
            base_url = provider.get_base_url()

            # Get first model from provider as default
            default_model = next(iter(provider.models.keys()), None)

            if platform and default_model:
                # Try to parse as CamelAI ModelType
                try:
                    model_type = ModelType(default_model)
                except ValueError:
                    model_type = default_model  # Use raw string

                return platform, model_type, provider.get_api_key(), base_url

    logger.warning("No configured LLM provider found in registry")
    return None, None, None, None


def get_provider_for_model(model_name: str) -> ProviderConfig | None:
    """Get the provider configuration for a specific model."""
    registry = get_provider_registry()
    return registry.get_model_provider(model_name)


def create_model(
    model_name: str | None,
    api_key: str | None = None,
    platform: ModelPlatformType | None = None,
    base_url: str | None = None,
) -> Any:
    """Create a CamelAI model instance.

    Args:
        model_name: Model name (e.g., "MINIMAX_M2_7", "GPT_4O", "mimo-v2.5"). If None, auto-detects.
        api_key: API key for the provider. If None, looks up from provider registry.
        platform: Model platform type. If None, auto-detects from provider.
        base_url: Custom base URL. If None, looks up from provider registry.

    Returns:
        CamelAI model instance.
    """
    # If model_name provided, try to find provider config
    if model_name:
        provider = get_provider_for_model(model_name)
        if provider:
            # Get config from provider
            if api_key is None:
                api_key = provider.get_api_key()
            if platform is None:
                platform = PLATFORM_MAP.get(provider.platform)
            if base_url is None:
                base_url = provider.get_base_url()

    # Fallback to auto-detection
    if model_name is None or api_key is None or platform is None:
        detected_platform, detected_model, detected_key, detected_url = detect_platform_and_key()

        if model_name is None:
            if detected_model:
                model_name = detected_model.value if hasattr(detected_model, "value") else detected_model
            else:
                model_name = "GPT_4O"  # Ultimate fallback

        if api_key is None:
            api_key = detected_key

        if platform is None:
            platform = detected_platform or ModelPlatformType.OPENAI

        if base_url is None:
            base_url = detected_url

    # Ensure we have a platform
    if platform is None:
        platform = ModelPlatformType.OPENAI

    # Try to use as Camel ModelType enum, otherwise use raw string
    try:
        model_type = ModelType(model_name)
        kwargs = {
            "model_platform": platform,
            "model_type": model_type,
            "api_key": api_key,
        }
    except ValueError:
        # For custom model names, use string directly
        kwargs = {
            "model_platform": platform,
            "model_type": model_name,
            "api_key": api_key,
        }

    # Add url for API endpoint
    if base_url:
        kwargs["url"] = base_url

    if not api_key:
        logger.warning("Creating model %s with no API key — calls will likely fail", model_name)

    try:
        return ModelFactory.create(**kwargs)
    except Exception as exc:
        logger.error("ModelFactory.create failed for model=%s platform=%s: %s", model_name, platform, exc)
        raise RuntimeError(f"Failed to create model '{model_name}' on platform '{platform}': {exc}") from exc
