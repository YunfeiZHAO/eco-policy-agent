"""
Custom exceptions for eco-policy-agent.

This module defines custom exception classes for better error handling
and more informative error messages.
"""

from typing import Optional, Any


class EcoPolicyAgentError(Exception):
    """Base exception for all eco-policy-agent errors."""

    def __init__(self, message: str, details: Optional[dict[str, Any]] = None):
        """
        Initialize base exception.

        Args:
            message: Error message
            details: Optional additional details about the error
        """
        self.message = message
        self.details = details or {}
        super().__init__(self.message)

    def __str__(self) -> str:
        """String representation with details."""
        if self.details:
            details_str = ", ".join(f"{k}={v}" for k, v in self.details.items())
            return f"{self.message} ({details_str})"
        return self.message


class DocumentParsingError(EcoPolicyAgentError):
    """Error during PDF document parsing."""

    pass


class ChunkingError(EcoPolicyAgentError):
    """Error during document chunking."""

    pass


class EmbeddingError(EcoPolicyAgentError):
    """Error during embedding generation."""

    pass


class VectorStoreError(EcoPolicyAgentError):
    """Error during vector store operations."""

    pass


class SearchError(EcoPolicyAgentError):
    """Error during search operations."""

    pass


class ConfigurationError(EcoPolicyAgentError):
    """Error in configuration."""

    pass


class AgentError(EcoPolicyAgentError):
    """Error during agent operations."""

    pass


class CacheError(EcoPolicyAgentError):
    """Error during caching operations."""

    pass


class APIError(EcoPolicyAgentError):
    """Error during API calls (LLM, embeddings, etc.)."""

    pass


class FileNotFoundError(EcoPolicyAgentError):
    """File not found error with context."""

    def __init__(self, file_path: str, purpose: str = ""):
        """
        Initialize file not found error.

        Args:
            file_path: Path to the missing file
            purpose: What the file was needed for
        """
        message = f"File not found: {file_path}"
        if purpose:
            message += f" (needed for {purpose})"
        super().__init__(message, {"file_path": file_path, "purpose": purpose})


class ModelNotAvailableError(EcoPolicyAgentError):
    """Requested model is not available."""

    def __init__(self, model_name: str):
        """
        Initialize model not available error.

        Args:
            model_name: Name of the unavailable model
        """
        super().__init__(
            f"Model '{model_name}' is not available",
            {"model_name": model_name}
        )


class IndexNotFoundError(EcoPolicyAgentError):
    """Vector store index not found."""

    def __init__(self, collection_name: str):
        """
        Initialize index not found error.

        Args:
            collection_name: Name of the missing collection
        """
        super().__init__(
            f"Index '{collection_name}' not found. Please index documents first.",
            {"collection_name": collection_name}
        )


class QueryTimeoutError(EcoPolicyAgentError):
    """Query execution timed out."""

    def __init__(self, query: str, timeout: float):
        """
        Initialize query timeout error.

        Args:
            query: The query that timed out
            timeout: Timeout duration in seconds
        """
        super().__init__(
            f"Query timed out after {timeout}s",
            {"query": query[:100], "timeout": timeout}
        )


class InvalidQueryError(EcoPolicyAgentError):
    """Invalid query provided."""

    def __init__(self, query: str, reason: str):
        """
        Initialize invalid query error.

        Args:
            query: The invalid query
            reason: Why the query is invalid
        """
        super().__init__(
            f"Invalid query: {reason}",
            {"query": query[:100], "reason": reason}
        )


class ResourceExhaustedError(EcoPolicyAgentError):
    """System resources exhausted (memory, disk, etc.)."""

    def __init__(self, resource_type: str, limit: Optional[float] = None):
        """
        Initialize resource exhausted error.

        Args:
            resource_type: Type of resource (memory, disk, etc.)
            limit: Resource limit that was exceeded
        """
        message = f"{resource_type} exhausted"
        if limit is not None:
            message += f" (limit: {limit})"
        super().__init__(message, {"resource_type": resource_type, "limit": limit})
