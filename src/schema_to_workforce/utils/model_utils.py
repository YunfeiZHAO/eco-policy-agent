"""Centralized LLM model creation utilities."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from camel.models import ModelFactory
from camel.types import ModelPlatformType, UnifiedModelType
from camel.utils.token_counting import BaseTokenCounter

from schema_to_workforce.utils.provider_registry import get_provider_registry
from schema_to_workforce.utils.context_budget import (
    QWEN_CONTEXT_CEILING, QWEN_EVIDENCE_BUDGET, QWEN_OUTPUT_RESERVE, conservative_size,
)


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
DEFAULT_MODEL_KEY = "qwen3.6-27b"


class ApproximateTokenCounter(BaseTokenCounter):
    """Small offline token counter for OpenAI-compatible providers.

    CamelAI's default OpenAI-compatible counter downloads the o200k tokenizer
    on first use. That can block local workflow startup when the Azure Blob
    endpoint is unreachable, before any LLM request is sent.
    """

    def encode(self, text: str) -> list[int]:
        # Conservative approximation: one token is about four characters.
        return list(range(max(1, (len(text) + 3) // 4)))

    def decode(self, token_ids: list[int]) -> str:
        return ""

    def count_tokens_from_messages(self, messages: list[dict[str, Any]]) -> int:
        total = 0
        for message in messages:
            total += 4
            for value in message.values():
                if isinstance(value, list):
                    total += sum(len(self.encode(str(item))) for item in value)
                else:
                    total += len(self.encode(str(value)))
        return total


class QwenWorkingModelType(UnifiedModelType):
    """Register a finite local ceiling without changing Camel's global cache."""
    def __new__(cls, value):
        return str.__new__(cls, str(value))

    @property
    def token_limit(self):
        return QWEN_CONTEXT_CEILING


class ConservativeQwenCounter(ApproximateTokenCounter):
    def encode(self, text):
        return list(range(max(1, len(text.encode("utf-8")))))

    def count_tokens_from_messages(self, messages):
        return conservative_size(messages)


def _install_offline_token_counter(model: Any, provider_name: str) -> Any:
    if provider_name in {"deepseek", "qwen", "mimo", "openai_compat"}:
        try:
            model._token_counter = ApproximateTokenCounter()
        except Exception:
            pass
    return model


def get_default_model_key() -> str | None:
    """Prefer Qwen3.6 27B; require its key when a model is created."""
    registry = get_provider_registry()
    preferred = registry.get_model_provider(DEFAULT_MODEL_KEY)
    if preferred and preferred.enabled:
        return DEFAULT_MODEL_KEY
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

    # Keep the existing non-streaming agent interface on Model Studio.
    # Do not add this provider-specific parameter for other endpoints/models.
    hostname = urlparse(base_url or "").hostname or ""
    if model_key == DEFAULT_MODEL_KEY and hostname.endswith(".aliyuncs.com"):
        kwargs["model_config_dict"] = {"extra_body": {"enable_thinking": False}}

    # hard coded model-specific config for max tokens — ideally this would be more dynamic/configurable
    if provider.platform == "anthropic" and model_key.startswith("claude-haiku"):
        kwargs["model_config_dict"] = {"max_tokens": 16384}

    model = ModelFactory.create(**kwargs)
    if model_key == DEFAULT_MODEL_KEY:
        model.model_type = QwenWorkingModelType(model_key)
        model._token_counter = ConservativeQwenCounter()
        model.evidence_input_budget = QWEN_EVIDENCE_BUDGET
        model.model_config_dict.setdefault("max_tokens", QWEN_OUTPUT_RESERVE)
        return model
    return _install_offline_token_counter(model, provider.name)
