"""
Input validation and sanitization utilities.

This module provides comprehensive input validation to ensure
data integrity and prevent security issues.
"""

import re
from pathlib import Path
from typing import List, Optional, Union

from eco_policy_agent.exceptions import InvalidQueryError


class ValidationError(Exception):
    """Raised when validation fails."""
    pass


def validate_query(query: str) -> str:
    """
    Validate and sanitize a user query.

    Args:
        query: Raw query string

    Returns:
        Sanitized query string

    Raises:
        InvalidQueryError: If query is invalid
    """
    if not isinstance(query, str):
        raise InvalidQueryError(str(query), "Query must be a string")

    # Check length
    if len(query) == 0:
        raise InvalidQueryError(query, "Query cannot be empty")

    if len(query) > 10000:
        raise InvalidQueryError(
            query[:100],
            f"Query too long (max 10000 chars, got {len(query)})"
        )

    # Remove excessive whitespace
    sanitized = " ".join(query.split())

    # Check for suspicious patterns (potential injection attempts)
    dangerous_patterns = [
        r"<script[^>]*>.*?</script>",  # Script tags
        r"javascript:",  # JavaScript protocol
        r"data:text/html",  # Data URI
    ]

    for pattern in dangerous_patterns:
        if re.search(pattern, sanitized, re.IGNORECASE):
            raise InvalidQueryError(
                query[:100],
                "Query contains potentially malicious content"
            )

    return sanitized


def validate_file_path(
    file_path: Union[str, Path],
    must_exist: bool = False,
    allowed_extensions: Optional[List[str]] = None,
) -> Path:
    """
    Validate a file path.

    Args:
        file_path: Path to validate
        must_exist: Whether the file must exist
        allowed_extensions: List of allowed file extensions (e.g., ['.pdf', '.txt'])

    Returns:
        Validated Path object

    Raises:
        InvalidQueryError: If path is invalid
    """
    path = Path(file_path)

    # Check for path traversal attempts
    if ".." in str(path):
        raise InvalidQueryError(
            str(path),
            "Path traversal detected"
        )

    # Check extension
    if allowed_extensions:
        if path.suffix.lower() not in [ext.lower() for ext in allowed_extensions]:
            raise InvalidQueryError(
                str(path),
                f"Invalid file extension. Allowed: {allowed_extensions}"
            )

    # Check existence if required
    if must_exist and not path.exists():
        from eco_policy_agent.exceptions import FileNotFoundError as EcoFileNotFoundError
        raise EcoFileNotFoundError(str(path), "document processing")

    return path


def validate_top_k(top_k: int) -> int:
    """
    Validate top_k parameter.

    Args:
        top_k: Number of results to retrieve

    Returns:
        Validated top_k value

    Raises:
        InvalidQueryError: If top_k is invalid
    """
    if not isinstance(top_k, int):
        try:
            top_k = int(top_k)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(top_k),
                "top_k must be an integer"
            ) from e

    if top_k < 1:
        raise InvalidQueryError(str(top_k), "top_k must be at least 1")

    if top_k > 100:
        raise InvalidQueryError(
            str(top_k),
            "top_k cannot exceed 100"
        )

    return top_k


def validate_alpha(alpha: float) -> float:
    """
    Validate hybrid search alpha parameter.

    Args:
        alpha: Alpha value for hybrid search (0-1)

    Returns:
        Validated alpha value

    Raises:
        InvalidQueryError: If alpha is invalid
    """
    if not isinstance(alpha, (int, float)):
        try:
            alpha = float(alpha)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(alpha),
                "alpha must be a number"
            ) from e

    if not 0.0 <= alpha <= 1.0:
        raise InvalidQueryError(
            str(alpha),
            "alpha must be between 0 and 1"
        )

    return float(alpha)


def validate_chunk_size(chunk_size: int) -> int:
    """
    Validate chunk_size parameter.

    Args:
        chunk_size: Size of document chunks

    Returns:
        Validated chunk_size

    Raises:
        InvalidQueryError: If chunk_size is invalid
    """
    if not isinstance(chunk_size, int):
        try:
            chunk_size = int(chunk_size)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(chunk_size),
                "chunk_size must be an integer"
            ) from e

    if chunk_size < 50:
        raise InvalidQueryError(
            str(chunk_size),
            "chunk_size must be at least 50 characters"
        )

    if chunk_size > 5000:
        raise InvalidQueryError(
            str(chunk_size),
            "chunk_size cannot exceed 5000 characters"
        )

    return chunk_size


def validate_overlap(overlap: int, chunk_size: int) -> int:
    """
    Validate chunk overlap parameter.

    Args:
        overlap: Chunk overlap size
        chunk_size: Chunk size (for validation)

    Returns:
        Validated overlap

    Raises:
        InvalidQueryError: If overlap is invalid
    """
    if not isinstance(overlap, int):
        try:
            overlap = int(overlap)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(overlap),
                "overlap must be an integer"
            ) from e

    if overlap < 0:
        raise InvalidQueryError(str(overlap), "overlap cannot be negative")

    if overlap >= chunk_size:
        raise InvalidQueryError(
            str(overlap),
            "overlap must be less than chunk_size"
        )

    return overlap


def validate_similarity_threshold(threshold: float) -> float:
    """
    Validate similarity threshold.

    Args:
        threshold: Similarity threshold (0-1)

    Returns:
        Validated threshold

    Raises:
        InvalidQueryError: If threshold is invalid
    """
    if not isinstance(threshold, (int, float)):
        try:
            threshold = float(threshold)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(threshold),
                "threshold must be a number"
            ) from e

    if not 0.0 <= threshold <= 1.0:
        raise InvalidQueryError(
            str(threshold),
            "threshold must be between 0 and 1"
        )

    return float(threshold)


def sanitize_metadata(metadata: dict) -> dict:
    """
    Sanitize metadata dictionary.

    Args:
        metadata: Raw metadata dictionary

    Returns:
        Sanitized metadata

    Raises:
        InvalidQueryError: If metadata contains invalid values
    """
    if not isinstance(metadata, dict):
        raise InvalidQueryError(
            str(type(metadata)),
            "metadata must be a dictionary"
        )

    sanitized = {}

    for key, value in metadata.items():
        # Sanitize keys
        if not isinstance(key, str):
            raise InvalidQueryError(
                str(key),
                "metadata keys must be strings"
            )

        # Remove dangerous keys
        dangerous_keys = ["password", "secret", "token", "api_key"]
        if any(dangerous in key.lower() for dangerous in dangerous_keys):
            continue  # Skip potentially sensitive keys

        # Sanitize string values
        if isinstance(value, str):
            # Truncate very long strings
            if len(value) > 10000:
                value = value[:10000] + "..."

        sanitized[key] = value

    return sanitized


def validate_search_method(method: str) -> str:
    """
    Validate search method parameter.

    Args:
        method: Search method (hybrid, vector, keyword)

    Returns:
        Validated method string

    Raises:
        InvalidQueryError: If method is invalid
    """
    valid_methods = ["hybrid", "vector", "bm25"]

    if not isinstance(method, str):
        raise InvalidQueryError(
            str(method),
            f"search_method must be a string, one of {valid_methods}"
        )

    method_lower = method.lower()
    if method_lower not in valid_methods:
        raise InvalidQueryError(
            method,
            f"Invalid search method. Must be one of: {valid_methods}"
        )

    return method_lower


def validate_timeout(timeout: Optional[float]) -> Optional[float]:
    """
    Validate timeout parameter.

    Args:
        timeout: Timeout in seconds (None for no timeout)

    Returns:
        Validated timeout or None

    Raises:
        InvalidQueryError: If timeout is invalid
    """
    if timeout is None:
        return None

    if not isinstance(timeout, (int, float)):
        try:
            timeout = float(timeout)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(timeout),
                "timeout must be a number or None"
            ) from e

    if timeout <= 0:
        raise InvalidQueryError(
            str(timeout),
            "timeout must be positive"
        )

    if timeout > 3600:  # 1 hour max
        raise InvalidQueryError(
            str(timeout),
            "timeout cannot exceed 3600 seconds (1 hour)"
        )

    return float(timeout)


def validate_batch_size(batch_size: int) -> int:
    """
    Validate batch size for operations.

    Args:
        batch_size: Batch size

    Returns:
        Validated batch size

    Raises:
        InvalidQueryError: If batch_size is invalid
    """
    if not isinstance(batch_size, int):
        try:
            batch_size = int(batch_size)
        except (ValueError, TypeError) as e:
            raise InvalidQueryError(
                str(batch_size),
                "batch_size must be an integer"
            ) from e

    if batch_size < 1:
        raise InvalidQueryError(str(batch_size), "batch_size must be at least 1")

    if batch_size > 1000:
        raise InvalidQueryError(
            str(batch_size),
            "batch_size cannot exceed 1000"
        )

    return batch_size


def validate_collection_name(name: str) -> str:
    """
    Validate collection name for vector store.

    Args:
        name: Collection name

    Returns:
        Validated collection name

    Raises:
        InvalidQueryError: If name is invalid
    """
    if not isinstance(name, str):
        raise InvalidQueryError(
            str(name),
            "collection name must be a string"
        )

    if len(name) == 0:
        raise InvalidQueryError(name, "collection name cannot be empty")

    if len(name) > 64:
        raise InvalidQueryError(
            name[:64],
            "collection name too long (max 64 chars)"
        )

    # Only allow alphanumeric, underscore, and hyphen
    if not re.match(r"^[a-zA-Z0-9_-]+$", name):
        raise InvalidQueryError(
            name,
            "collection name can only contain letters, numbers, underscore, and hyphen"
        )

    return name


# Convenience class for validation

class InputValidator:
    """
    Comprehensive input validator for RAG pipeline.

    Provides validation for all common pipeline inputs.
    """

    def __init__(
        self,
        max_query_length: int = 10000,
        max_top_k: int = 100,
        default_top_k: int = 5,
        default_alpha: float = 0.5,
    ):
        """
        Initialize input validator.

        Args:
            max_query_length: Maximum allowed query length
            max_top_k: Maximum allowed top_k value
            default_top_k: Default top_k value
            default_alpha: Default alpha for hybrid search
        """
        self.max_query_length = max_query_length
        self.max_top_k = max_top_k
        self.default_top_k = default_top_k
        self.default_alpha = default_alpha

    def validate_query_params(
        self,
        query: str,
        top_k: Optional[int] = None,
        search_method: str = "hybrid",
        alpha: Optional[float] = None,
    ) -> dict:
        """
        Validate all query parameters.

        Args:
            query: Query string
            top_k: Number of results
            search_method: Search method
            alpha: Hybrid search alpha

        Returns:
            Dictionary of validated parameters
        """
        validated = {
            "query": validate_query(query),
            "search_method": validate_search_method(search_method),
            "top_k": validate_top_k(top_k or self.default_top_k),
        }

        # Only validate alpha if using hybrid search
        if validated["search_method"] == "hybrid":
            validated["alpha"] = validate_alpha(alpha or self.default_alpha)
        else:
            validated["alpha"] = None

        return validated

    def validate_indexing_params(
        self,
        chunk_size: int,
        chunk_overlap: int,
        chunking_strategy: str,
    ) -> dict:
        """
        Validate indexing parameters.

        Args:
            chunk_size: Chunk size
            chunk_overlap: Chunk overlap
            chunking_strategy: Chunking strategy

        Returns:
            Dictionary of validated parameters
        """
        validated_size = validate_chunk_size(chunk_size)
        validated_overlap = validate_overlap(chunk_overlap, validated_size)

        return {
            "chunk_size": validated_size,
            "chunk_overlap": validated_overlap,
            "chunking_strategy": chunking_strategy,
        }
