"""Centralized LLM model detection and creation utilities."""

from __future__ import annotations

import os
from typing import Any

from camel.models import ModelFactory
from camel.types import ModelPlatformType, ModelType


def detect_platform_and_key() -> tuple[ModelPlatformType | None, ModelType | None, str | None, str | None]:
    """Detect the best available LLM platform, model type, API key, and base URL.

    Priority: MiniMax (Anthropic) > OpenAI (or MiMo via OpenAI) > Zhipu > Google
    """
    # 1. MiniMax (Anthropic-compatible API) - explicit MINIMAX_API_KEY
    minimax_key = os.getenv("MINIMAX_API_KEY")
    minimax_base = os.getenv("MINIMAX_BASE_URL", "https://api.minimax.io/anthropic")
    if minimax_key:
        return (
            ModelPlatformType.ANTHROPIC,
            ModelType.MINIMAX_M2_7,
            minimax_key,
            minimax_base,
        )

    # 2. OpenAI (or MiMo via OpenAI-compatible API)
    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        openai_base = os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_BASE")
        # Return base_url so MiMo /v1 endpoints work
        return ModelPlatformType.OPENAI, ModelType.GPT_4O, openai_key, openai_base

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
        model_name: Model name (e.g., "MINIMAX_M2_7", "GPT_4O", "mimo-v2.5"). If None, uses env var or default.
        api_key: API key for the provider.
        platform: Model platform type. If None, auto-detects from env.
        base_url: Custom base URL for the API endpoint.

    Returns:
        CamelAI model instance.
    """
    if model_name is None:
        model_name = os.getenv("MINIMAX_MODEL", "MINIMAX_M2_7")

    if platform is None:
        # Auto-detect platform: if OPENAI_BASE_URL is set, use OPENAI platform
        openai_base = os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_BASE")
        if openai_base:
            platform = ModelPlatformType.OPENAI
        else:
            platform = ModelPlatformType.ANTHROPIC

    # Handle base URL for different platforms
    if base_url is None:
        if platform == ModelPlatformType.OPENAI:
            base_url = os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_BASE")
        elif platform == ModelPlatformType.ANTHROPIC:
            base_url = os.getenv("MINIMAX_BASE_URL", "https://api.minimax.io/anthropic")

    # Map Camel model names to actual API model names for MiMo/OpenAI
    # MINIMAX_M2_7 -> mimo-v2.5 for MiMo OpenAI endpoint
    actual_model_name = model_name
    if platform == ModelPlatformType.OPENAI and base_url and "xiaomimimo" in base_url:
        minimax_to_mimo = {
            "MINIMAX_M2_7": "mimo-v2.5",
            "MINIMAX_M2_7_HIGHSPEED": "mimo-v2.5",
            "MINIMAX_M2_1": "mimo-v2.5",
            "MINIMAX_M2_1_LIGHTNING": "mimo-v2.5",
            "MINIMAX_M2": "mimo-v2.5",
        }
        actual_model_name = minimax_to_mimo.get(model_name, model_name)

    # Try to use as Camel ModelType enum, otherwise use raw string
    try:
        model_type = ModelType(actual_model_name)
        kwargs = {
            "model_platform": platform,
            "model_type": model_type,
            "api_key": api_key,
        }
    except ValueError:
        # For custom model names (like "mimo-v2.5"), use string directly
        # CamelAI supports this via model_type parameter
        kwargs = {
            "model_platform": platform,
            "model_type": actual_model_name,
            "api_key": api_key,
        }

    # Add url for API endpoint
    if base_url:
        kwargs["url"] = base_url

    return ModelFactory.create(**kwargs)