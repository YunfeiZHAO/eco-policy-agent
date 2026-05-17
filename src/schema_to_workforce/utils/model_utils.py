"""Centralized LLM model detection and creation utilities."""

from __future__ import annotations

import os
from typing import Any

from camel.models import ModelFactory
from camel.types import ModelPlatformType, ModelType


def detect_platform_and_key() -> tuple[ModelPlatformType | None, ModelType | None, str | None, str | None]:
    """Detect the best available LLM platform, model type, API key, and base URL.

    Priority: MiniMax > OpenAI > Zhipu > Google
    """
    # 1. MiniMax (Anthropic-compatible API)
    minimax_key = os.getenv("MINIMAX_API_KEY")
    minimax_base = os.getenv("MINIMAX_BASE_URL", "https://api.minimax.io/anthropic")
    if minimax_key:
        return (
            ModelPlatformType.ANTHROPIC,
            ModelType.MINIMAX_M2_7,
            minimax_key,
            minimax_base,
        )

    # 2. OpenAI
    if os.getenv("OPENAI_API_KEY"):
        return ModelPlatformType.OPENAI, ModelType.GPT_4O, os.getenv("OPENAI_API_KEY"), None

    # 3. Zhipu
    if os.getenv("ZHIPU_API_KEY"):
        return ModelPlatformType.ZHIPU, ModelType.GLM_4_AIR, os.getenv("ZHIPU_API_KEY"), None

    # 4. Google
    if os.getenv("GOOGLE_API_KEY"):
        return ModelPlatformType.GEMINI, ModelType.GEMINI_2_0_FLASH, os.getenv("GOOGLE_API_KEY"), None

    return None, None, None, None


def create_model(
    model_name: str | None,
    api_key: str,
    platform: ModelPlatformType | None = None,
    base_url: str | None = None,
) -> Any:
    """Create a CamelAI model instance.

    Args:
        model_name: Model name (e.g., "MINIMAX_M2_7", "GPT_4O"). If None, uses env var or default.
        api_key: API key for the provider.
        platform: Model platform type. If None, defaults to ANTHROPIC (MiniMax).
        base_url: Custom base URL for Anthropic-compatible endpoints.

    Returns:
        CamelAI model instance.
    """
    if model_name is None:
        model_name = os.getenv("MINIMAX_MODEL", "MINIMAX_M2_7")

    try:
        model_type = ModelType(model_name)
    except ValueError:
        model_type = ModelType.MINIMAX_M2_7

    if platform is None:
        platform = ModelPlatformType.ANTHROPIC

    # minimax special case handling for base URL
    if model_type == ModelType.MINIMAX_M2_7:
        platform = ModelPlatformType.ANTHROPIC
        if base_url is None:
            base_url = os.getenv("MINIMAX_BASE_URL", "https://api.minimax.io/anthropic")

    kwargs = {
        "model_platform": platform,
        "model_type": model_type,
        "api_key": api_key,
    }

    # Add url for Anthropic platform (MiniMax, etc.)
    if base_url:
        kwargs["url"] = base_url

    return ModelFactory.create(**kwargs)