"""
Configuration module for eco-policy-agent.

This module contains centralized configuration management.
"""

from eco_policy_agent.config.logging import (
    LoggingContext,
    get_logger,
    log_exception,
    log_function_call,
    setup_logging,
)
from eco_policy_agent.config.settings import (
    APIConfig,
    BaseConfig,
    CacheConfig,
    ChunkingConfig,
    LLMConfig,
    MonitoringConfig,
    SearchConfig,
    SecurityConfig,
    VectorStoreConfig,
    WebUIConfig,
    get_config,
    reset_config,
)

__all__ = [
    # Logging
    "setup_logging",
    "get_logger",
    "LoggingContext",
    "log_function_call",
    "log_exception",
    # Settings
    "get_config",
    "reset_config",
    "BaseConfig",
    "VectorStoreConfig",
    "ChunkingConfig",
    "SearchConfig",
    "CacheConfig",
    "APIConfig",
    "WebUIConfig",
    "MonitoringConfig",
    "LLMConfig",
    "SecurityConfig",
]
