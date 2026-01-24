"""
REST API for eco-policy-agent.

Provides programmatic access to RAG functionality via REST endpoints.
"""

from .app import app, run_server
from .errors import (
    CacheError,
    ChunkingError,
    ConfigurationError,
    DocumentNotFoundError,
    EcoPolicyAPIError,
    EmbeddingModelError,
    FileUploadError,
    ParsingError,
    QueryValidationError,
    RateLimitExceededError,
    VectorStoreError,
    error_monitor,
    setup_error_handlers,
)
from .security import (
    FileValidator,
    RateLimitMiddleware,
    SecurityConfig,
    SecurityHeadersMiddleware,
    get_cors_config,
)

__all__ = [
    "app",
    "run_server",
    "SecurityConfig",
    "RateLimitMiddleware",
    "SecurityHeadersMiddleware",
    "FileValidator",
    "get_cors_config",
    "EcoPolicyAPIError",
    "DocumentNotFoundError",
    "VectorStoreError",
    "EmbeddingModelError",
    "QueryValidationError",
    "FileUploadError",
    "RateLimitExceededError",
    "CacheError",
    "ConfigurationError",
    "ParsingError",
    "ChunkingError",
    "setup_error_handlers",
    "error_monitor",
]
