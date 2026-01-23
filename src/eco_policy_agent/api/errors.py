"""
Comprehensive error handling for the eco-policy-agent API.

Provides:
- Custom exception classes
- Global exception handlers
- Detailed error responses
- Error logging
- Recovery suggestions
"""

import logging
import traceback
import sys
from typing import Dict, Any, Optional, List
from pathlib import Path
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import ValidationError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)


# =============================================================================
# Custom Exceptions
# =============================================================================

class EcoPolicyAPIError(Exception):
    """Base exception for all API errors."""

    def __init__(
        self,
        message: str,
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
        details: Optional[Dict[str, Any]] = None,
        suggestion: Optional[str] = None,
    ):
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}
        self.suggestion = suggestion
        super().__init__(self.message)


class DocumentNotFoundError(EcoPolicyAPIError):
    """Document not found in the system."""

    def __init__(self, document_id: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=f"Document '{document_id}' not found",
            status_code=404,
            error_code="DOCUMENT_NOT_FOUND",
            details=details or {"document_id": document_id},
            suggestion="Verify the document exists and has been indexed",
        )


class VectorStoreError(EcoPolicyAPIError):
    """Vector store operation failed."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        suggestion: Optional[str] = None,
    ):
        super().__init__(
            message=message,
            status_code=500,
            error_code="VECTOR_STORE_ERROR",
            details=details,
            suggestion=suggestion or "Check if ChromaDB is running and accessible",
        )


class EmbeddingModelError(EcoPolicyAPIError):
    """Embedding model operation failed."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            status_code=500,
            error_code="EMBEDDING_MODEL_ERROR",
            details=details,
            suggestion="Check if embedding model is downloaded and accessible",
        )


class QueryValidationError(EcoPolicyAPIError):
    """Query validation failed."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            status_code=400,
            error_code="QUERY_VALIDATION_ERROR",
            details=details,
            suggestion="Check query parameters and format",
        )


class FileUploadError(EcoPolicyAPIError):
    """File upload validation failed."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            status_code=400,
            error_code="FILE_UPLOAD_ERROR",
            details=details,
            suggestion="Check file format, size, and content",
        )


class RateLimitExceededError(EcoPolicyAPIError):
    """Rate limit exceeded."""

    def __init__(
        self,
        limit: int,
        window: int,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=f"Rate limit exceeded: {limit} requests per {window} seconds",
            status_code=429,
            error_code="RATE_LIMIT_EXCEEDED",
            details=details or {"limit": limit, "window": window},
            suggestion=f"Wait {window} seconds before retrying",
        )


class CacheError(EcoPolicyAPIError):
    """Cache operation failed."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            status_code=500,
            error_code="CACHE_ERROR",
            details=details,
            suggestion="Clear cache and retry",
        )


class ConfigurationError(EcoPolicyAPIError):
    """Configuration error."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            status_code=500,
            error_code="CONFIGURATION_ERROR",
            details=details,
            suggestion="Check configuration files and environment variables",
        )


class ParsingError(EcoPolicyAPIError):
    """Document parsing failed."""

    def __init__(
        self,
        message: str,
        file_path: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        details = details or {}
        if file_path:
            details["file_path"] = file_path

        super().__init__(
            message=message,
            status_code=400,
            error_code="PARSING_ERROR",
            details=details,
            suggestion="Check if file is a valid PDF or text document",
        )


class ChunkingError(EcoPolicyAPIError):
    """Text chunking failed."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(
            message=message,
            status_code=500,
            error_code="CHUNKING_ERROR",
            details=details,
            suggestion="Check chunking parameters and document content",
        )


# =============================================================================
# Error Response Models
# =============================================================================

class ErrorResponse:
    """Standard error response format."""

    @staticmethod
    def create(
        message: str,
        error_code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
        suggestion: Optional[str] = None,
        path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create standardized error response."""
        response = {
            "error": True,
            "message": message,
            "error_code": error_code,
            "status_code": status_code,
        }

        if details:
            response["details"] = details

        if suggestion:
            response["suggestion"] = suggestion

        if path:
            response["path"] = path

        return response


# =============================================================================
# Exception Handlers
# =============================================================================

async def eco_policy_api_error_handler(
    request: Request,
    exc: EcoPolicyAPIError,
) -> JSONResponse:
    """Handle custom EcoPolicyAPIError exceptions."""
    logger.error(
        f"API Error: {exc.error_code} - {exc.message}",
        extra={
            "error_code": exc.error_code,
            "status_code": exc.status_code,
            "path": request.url.path,
            "details": exc.details,
        },
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse.create(
            message=exc.message,
            error_code=exc.error_code,
            status_code=exc.status_code,
            details=exc.details,
            suggestion=exc.suggestion,
            path=request.url.path,
        ),
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Handle standard HTTP exceptions."""
    logger.warning(
        f"HTTP Exception: {exc.status_code} - {exc.detail}",
        extra={
            "status_code": exc.status_code,
            "path": request.url.path,
        },
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse.create(
            message=str(exc.detail),
            error_code="HTTP_ERROR",
            status_code=exc.status_code,
            path=request.url.path,
        ),
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Handle Pydantic validation errors."""
    errors = []
    for error in exc.errors():
        errors.append({
            "field": ".".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        })

    logger.warning(
        f"Validation Error: {len(errors)} errors",
        extra={
            "path": request.url.path,
            "errors": errors,
        },
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse.create(
            message="Request validation failed",
            error_code="VALIDATION_ERROR",
            status_code=422,
            details={"errors": errors},
            suggestion="Check request format and parameter types",
            path=request.url.path,
        ),
    )


async def general_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Handle all other exceptions."""
    # Log the full traceback
    logger.error(
        f"Unhandled Exception: {type(exc).__name__} - {str(exc)}",
        extra={
            "path": request.url.path,
            "exception_type": type(exc).__name__,
        },
    )

    # Log traceback at debug level
    logger.debug(traceback.format_exc())

    # Return generic error to avoid leaking information
    return JSONResponse(
        status_code=500,
        content=ErrorResponse.create(
            message="An unexpected error occurred",
            error_code="INTERNAL_ERROR",
            status_code=500,
            suggestion="Please try again later or contact support if the issue persists",
            path=request.url.path,
        ),
    )


# =============================================================================
# Error Handler Setup
# =============================================================================

def setup_error_handlers(app):
    """Register all error handlers with the FastAPI app."""
    from fastapi import FastAPI

    # Custom API errors
    app.add_exception_handler(EcoPolicyAPIError, eco_policy_api_error_handler)

    # HTTP exceptions
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)

    # Validation errors
    app.add_exception_handler(RequestValidationError, validation_exception_handler)

    # General exceptions
    app.add_exception_handler(Exception, general_exception_handler)

    logger.info("Error handlers registered")


# =============================================================================
# Recovery Suggestions
# =============================================================================

class RecoverySuggestionProvider:
    """Provide recovery suggestions for common errors."""

    _suggestions: Dict[str, List[str]] = {
        "VECTOR_STORE_ERROR": [
            "Check if ChromaDB is running",
            "Verify vector store connection settings",
            "Try resetting the vector store",
            "Check available disk space",
        ],
        "EMBEDDING_MODEL_ERROR": [
            "Check if embedding model is downloaded",
            "Verify model path in configuration",
            "Try clearing the model cache",
            "Check available memory",
        ],
        "QUERY_VALIDATION_ERROR": [
            "Check query syntax",
            "Verify parameter values",
            "Check query length limits",
            "Review search method options",
        ],
        "FILE_UPLOAD_ERROR": [
            "Check file format (PDF, TXT, DOC, DOCX)",
            "Verify file size limits",
            "Check file is not corrupted",
            "Try re-saving the file",
        ],
        "RATE_LIMIT_EXCEEDED": [
            "Wait before retrying",
            "Reduce request frequency",
            "Contact admin for rate limit increase",
        ],
        "CACHE_ERROR": [
            "Clear the cache",
            "Check cache directory permissions",
            "Verify cache configuration",
            "Disable cache temporarily",
        ],
        "PARSING_ERROR": [
            "Verify file is a valid format",
            "Check file is not corrupted",
            "Try converting file to plain text",
            "Check file encoding",
        ],
        "CHUNKING_ERROR": [
            "Check chunk size parameters",
            "Verify document has content",
            "Try different chunking strategy",
            "Check for special characters in text",
        ],
    }

    @classmethod
    def get_suggestions(cls, error_code: str) -> List[str]:
        """Get recovery suggestions for an error code."""
        return cls._suggestions.get(error_code, ["Contact support for assistance"])


# =============================================================================
# Error Monitoring
# =============================================================================

class ErrorMonitor:
    """Monitor and track errors for analysis."""

    def __init__(self):
        self._error_counts: Dict[str, int] = {}
        self._last_reset = None

    def record_error(self, error_code: str, details: Optional[Dict[str, Any]] = None):
        """Record an error occurrence."""
        self._error_counts[error_code] = self._error_counts.get(error_code, 0) + 1

        logger.warning(
            f"Error recorded: {error_code}",
            extra={
                "error_code": error_code,
                "details": details,
                "total_occurrences": self._error_counts[error_code],
            },
        )

    def get_error_stats(self) -> Dict[str, int]:
        """Get error statistics."""
        return self._error_counts.copy()

    def get_most_common_errors(self, top_n: int = 10) -> List[tuple]:
        """Get most common errors."""
        return sorted(
            self._error_counts.items(),
            key=lambda x: x[1],
            reverse=True,
        )[:top_n]

    def reset_stats(self):
        """Reset error statistics."""
        self._error_counts.clear()
        self._last_reset = None
        logger.info("Error statistics reset")


# Global error monitor instance
error_monitor = ErrorMonitor()
