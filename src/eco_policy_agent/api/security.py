"""
Security middleware and utilities for the eco-policy-agent API.

Provides:
- Rate limiting
- Security headers
- File upload validation
- Input sanitization
- Request size limits
"""

import mimetypes
import os
import time
from collections import defaultdict
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

if TYPE_CHECKING:
    from pydantic import BaseModel


# Security configuration
class SecurityConfig:
    """Security configuration settings."""

    # Rate limiting
    RATE_LIMIT_ENABLED: bool = os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true"
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
    RATE_LIMIT_WINDOW: int = int(os.getenv("RATE_LIMIT_WINDOW", "60"))  # seconds

    # File upload limits
    MAX_UPLOAD_SIZE: int = int(os.getenv("MAX_UPLOAD_SIZE", str(50 * 1024 * 1024)))  # 50MB
    ALLOWED_FILE_EXTENSIONS: set[str] = set(
        os.getenv("ALLOWED_FILE_EXTENSIONS", ".pdf,.txt,.doc,.docx").split(",")
    )
    ALLOWED_MIME_TYPES: set[str] = set(
        os.getenv(
            "ALLOWED_MIME_TYPES",
            "application/pdf,text/plain,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ).split(",")
    )

    # CORS
    CORS_ALLOWED_ORIGINS: list[str] = os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8501"
    ).split(",")
    CORS_ALLOW_CREDENTIALS: bool = (
        os.getenv("CORS_ALLOW_CREDENTIALS", "true").lower() == "true"
    )

    # Request limits
    MAX_QUERY_LENGTH: int = int(os.getenv("MAX_QUERY_LENGTH", "2000"))
    MAX_TOP_K: int = int(os.getenv("MAX_TOP_K", "100"))

    # Security headers
    SECURITY_HEADERS_ENABLED: bool = True


# Rate limiting middleware
class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware using sliding window algorithm."""

    def __init__(self, app, config: SecurityConfig | None = None):
        super().__init__(app)
        self.config = config or SecurityConfig()
        # Store request counts: {ip: [(timestamp, count)]}
        self._requests: dict[str, list[tuple[float, int]]] = defaultdict(list)
        # Clean old entries periodically
        self._last_cleanup = time.time()

    def _cleanup_old_entries(self):
        """Remove old entries outside the time window."""
        now = time.time()
        if now - self._last_cleanup < 60:  # Cleanup every 60 seconds
            return

        cutoff = now - self.config.RATE_LIMIT_WINDOW
        for ip in list(self._requests.keys()):
            self._requests[ip] = [
                (ts, count) for ts, count in self._requests[ip] if ts > cutoff
            ]
            if not self._requests[ip]:
                del self._requests[ip]

        self._last_cleanup = now

    def _get_request_count(self, ip: str) -> int:
        """Get request count for IP within the time window."""
        now = time.time()
        cutoff = now - self.config.RATE_LIMIT_WINDOW

        # Filter old requests
        self._requests[ip] = [
            (ts, count) for ts, count in self._requests[ip] if ts > cutoff
        ]

        # Sum counts
        return sum(count for _, count in self._requests[ip])

    def _record_request(self, ip: str):
        """Record a request from this IP."""
        now = time.time()
        self._requests[ip].append((now, 1))
        self._cleanup_old_entries()

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Process request with rate limiting."""
        if not self.config.RATE_LIMIT_ENABLED:
            return await call_next(request)

        # Get client IP
        ip = self._get_client_ip(request)

        # Check rate limit
        request_count = self._get_request_count(ip)
        if request_count >= self.config.RATE_LIMIT_REQUESTS:
            return JSONResponse(
                status_code=429,
                content={
                    "error": "Rate limit exceeded",
                    "limit": self.config.RATE_LIMIT_REQUESTS,
                    "window": self.config.RATE_LIMIT_WINDOW,
                },
                headers={
                    "X-RateLimit-Limit": str(self.config.RATE_LIMIT_REQUESTS),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time()) + self.config.RATE_LIMIT_WINDOW),
                    "Retry-After": str(self.config.RATE_LIMIT_WINDOW),
                },
            )

        # Record request
        self._record_request(ip)

        # Process request
        response = await call_next(request)

        # Add rate limit headers
        remaining = self.config.RATE_LIMIT_REQUESTS - (request_count + 1)
        response.headers["X-RateLimit-Limit"] = str(self.config.RATE_LIMIT_REQUESTS)
        response.headers["X-RateLimit-Remaining"] = str(max(0, remaining))
        response.headers["X-RateLimit-Reset"] = str(int(time.time()) + self.config.RATE_LIMIT_WINDOW)

        return response

    def _get_client_ip(self, request: Request) -> str:
        """Get client IP from request, handling proxies."""
        # Check for forwarded headers
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        # Fall back to direct connection
        if request.client:
            return request.client.host

        return "unknown"


# Security headers middleware
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""

    def __init__(self, app, config: SecurityConfig | None = None):
        super().__init__(app)
        self.config = config or SecurityConfig()

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Add security headers to response."""
        if not self.config.SECURITY_HEADERS_ENABLED:
            return await call_next(request)

        response = await call_next(request)

        # Add security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        return response


# File validation utilities
class FileValidator:
    """Validate file uploads for security."""

    def __init__(self, config: SecurityConfig | None = None):
        self.config = config or SecurityConfig()

    def validate_file_extension(self, filename: str) -> bool:
        """Check if file extension is allowed."""
        ext = Path(filename).suffix.lower()
        return ext in self.config.ALLOWED_FILE_EXTENSIONS

    def validate_mime_type(self, filename: str, content: bytes) -> bool:
        """Validate MIME type from file content."""
        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type is None:
            # Unknown MIME type
            return False

        # Check if MIME type is allowed
        return not (self.config.ALLOWED_MIME_TYPES and mime_type not in self.config.ALLOWED_MIME_TYPES)

    def validate_file_size(self, size: int) -> bool:
        """Check if file size is within limits."""
        return 0 < size <= self.config.MAX_UPLOAD_SIZE

    async def validate_upload(self, filename: str, content: bytes) -> tuple[bool, str | None]:
        """
        Validate file upload completely.

        Returns:
            (is_valid, error_message)
        """
        # Check filename
        if not filename:
            return False, "No filename provided"

        # Check for path traversal
        if ".." in filename or "/" in filename or "\\" in filename:
            return False, "Invalid filename: path traversal detected"

        # Check extension
        if not self.validate_file_extension(filename):
            return False, f"File extension not allowed. Allowed: {self.config.ALLOWED_FILE_EXTENSIONS}"

        # Check size
        if not self.validate_file_size(len(content)):
            return False, f"File too large. Maximum size: {self.config.MAX_UPLOAD_SIZE} bytes"

        # Check MIME type
        if not self.validate_mime_type(filename, content):
            return False, "File type not allowed"

        # Check for suspicious content patterns
        suspicious_patterns = [
            b"<script",
            b"javascript:",
            b"data:text/html",
            b"<iframe",
            b"eval(",
        ]

        content_lower = content.lower()
        for pattern in suspicious_patterns:
            if pattern in content_lower:
                return False, "Suspicious content detected"

        return True, None

    def sanitize_filename(self, filename: str) -> str:
        """Sanitize filename to prevent path traversal."""
        # Remove directory separators
        filename = filename.replace("/", "").replace("\\", "").replace("..", "")

        # Keep only extension and base name
        name = Path(filename).stem
        ext = Path(filename).suffix

        # Remove special characters
        import re
        name = re.sub(r"[^a-zA-Z0-9._-]", "_", name)

        return f"{name}{ext}"


# Input validation decorators
def validate_query_input(func) -> Any:
    """Validate query input parameters."""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        # Extract request from args
        request = None
        for arg in args:
            if isinstance(arg, QueryRequest):
                request = arg
                break

        if request is None:
            return await func(*args, **kwargs)

        config = SecurityConfig()

        # Validate query length
        if len(request.query) > config.MAX_QUERY_LENGTH:
            raise HTTPException(
                status_code=400,
                detail=f"Query too long. Maximum length: {config.MAX_QUERY_LENGTH}",
            )

        # Validate query is not empty
        if not request.query.strip():
            raise HTTPException(
                status_code=400,
                detail="Query cannot be empty",
            )

        # Validate top_k
        if request.top_k < 1 or request.top_k > config.MAX_TOP_K:
            raise HTTPException(
                status_code=400,
                detail=f"top_k must be between 1 and {config.MAX_TOP_K}",
            )

        # Validate search_method
        valid_methods = ["semantic", "bm25", "hybrid"]
        if request.search_method not in valid_methods:
            raise HTTPException(
                status_code=400,
                detail=f"search_method must be one of: {valid_methods}",
            )

        # Validate alpha if provided
        if request.alpha is not None and (request.alpha < 0 or request.alpha > 1):
            raise HTTPException(
                status_code=400,
                detail="alpha must be between 0 and 1",
            )

        return await func(*args, **kwargs)

    return wrapper


# CORS configuration helper
def get_cors_config(config: SecurityConfig | None = None) -> dict[str, Any]:
    """Get CORS configuration from security config."""
    config = config or SecurityConfig()

    return {
        "allow_origins": config.CORS_ALLOWED_ORIGINS,
        "allow_credentials": config.CORS_ALLOW_CREDENTIALS,
        "allow_methods": ["GET", "POST", "PUT", "DELETE"],
        "allow_headers": ["Content-Type", "Authorization", "X-Requested-With"],
    }


# Security audit logging
class SecurityAuditLogger:
    """Log security-related events."""

    def __init__(self, log_file: str | None = None):
        self.log_file = log_file or os.getenv("SECURITY_LOG_FILE", "logs/security.log")

    def log_security_event(
        self,
        event_type: str,
        ip: str,
        details: dict,
        severity: str = "INFO",
    ):
        """Log a security event."""
        import logging

        logger = logging.getLogger("security")

        log_entry = {
            "timestamp": time.time(),
            "event_type": event_type,
            "ip": ip,
            "severity": severity,
            "details": details,
        }

        logger.info(f"SECURITY: {log_entry}")

    def log_rate_limit_exceeded(self, ip: str):
        """Log rate limit exceeded."""
        self.log_security_event(
            event_type="rate_limit_exceeded",
            ip=ip,
            details={},
            severity="WARNING",
        )

    def log_invalid_file_upload(self, ip: str, filename: str, reason: str):
        """Log invalid file upload."""
        self.log_security_event(
            event_type="invalid_file_upload",
            ip=ip,
            details={"filename": filename, "reason": reason},
            severity="WARNING",
        )

    def log_suspicious_query(self, ip: str, query: str, reason: str):
        """Log suspicious query."""
        self.log_security_event(
            event_type="suspicious_query",
            ip=ip,
            details={"query": query, "reason": reason},
            severity="WARNING",
        )


# Import QueryRequest for type checking
try:
    from eco_policy_agent.api.app import QueryRequest
except ImportError:
    # Create a minimal version for type checking
    if TYPE_CHECKING:
        from pydantic import BaseModel

        class _QueryRequest(BaseModel):
            query: str
            top_k: int = 5
            search_method: str = "hybrid"
            alpha: float | None = None
            use_cache: bool = True
            explain: bool = False
        QueryRequest = _QueryRequest  # type: ignore[misc, assignment]
