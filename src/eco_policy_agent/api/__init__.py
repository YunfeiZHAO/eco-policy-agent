"""
REST API for eco-policy-agent.

Provides programmatic access to RAG functionality via REST endpoints.
"""

from .app import app, run_server
from .security import (
    SecurityConfig,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    FileValidator,
    get_cors_config,
)
from .errors import (
    EcoPolicyAPIError,
    DocumentNotFoundError,
    VectorStoreError,
    EmbeddingModelError,
    QueryValidationError,
    FileUploadError,
    RateLimitExceededError,
    CacheError,
    ConfigurationError,
    ParsingError,
    ChunkingError,
    setup_error_handlers,
    error_monitor,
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
