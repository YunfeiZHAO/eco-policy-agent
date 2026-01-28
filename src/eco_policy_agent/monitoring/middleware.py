"""
Monitoring middleware for FastAPI.

This module provides request/response monitoring and metrics collection.
"""

import time
from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from eco_policy_agent.monitoring.prometheus import get_prometheus_metrics


class MonitoringMiddleware(BaseHTTPMiddleware):
    """
    Middleware for monitoring API requests.

    Tracks:
    - Request count
    - Request duration
    - Response status codes
    - Error rates
    """

    def __init__(self, app: ASGIApp):
        """
        Initialize monitoring middleware.

        Args:
            app: ASGI application
        """
        super().__init__(app)
        self.metrics = get_prometheus_metrics()

    async def dispatch(
        self,
        request: Request,
        call_next: Callable,
    ) -> Response:
        """
        Process request and collect metrics.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response
        """
        start_time = time.time()

        # Process request
        try:
            response = await call_next(request)

            # Record success metrics
            duration = time.time() - start_time
            self._record_request_metrics(request, response, duration, success=True)

            return response  # type: ignore[no-any-return]

        except Exception as e:
            # Record error metrics
            duration = time.time() - start_time
            self._record_error(request, str(e), duration)

            # Re-raise exception
            raise

    def _record_request_metrics(
        self,
        request: Request,
        response: Response,
        duration: float,
        success: bool,
    ) -> None:
        """
        Record request metrics.

        Args:
            request: Request object
            response: Response object
            duration: Request duration
            success: Whether request succeeded
        """
        # Get endpoint path
        path = request.url.path

        # Record metrics (you could add more specific metrics here)
        # For now, we'll use the general query metrics
        if path.startswith("/api/v1/query"):
            self.metrics.record_query(
                method="api",
                duration=duration,
                success=success,
            )

    def _record_error(
        self,
        request: Request,
        error_message: str,
        duration: float,
    ) -> None:
        """
        Record error metrics.

        Args:
            request: Request object
            error_message: Error message
            duration: Request duration
        """
        # Determine error type
        error_type = "unknown_error"
        if "timeout" in error_message.lower():
            error_type = "timeout"
        elif "validation" in error_message.lower():
            error_type = "validation_error"
        elif "not_found" in error_message.lower():
            error_type = "not_found"

        # Record error
        self.metrics.record_error(
            error_type=error_type,
            component="api",
        )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for logging API requests.

    Logs:
    - Request details (method, path, headers)
    - Response details (status, duration)
    - Error details
    """

    def __init__(
        self,
        app: ASGIApp,
        log_level: str = "INFO",
    ):
        """
        Initialize request logging middleware.

        Args:
            app: ASGI application
            log_level: Logging level
        """
        super().__init__(app)
        self.log_level = log_level

    async def dispatch(
        self,
        request: Request,
        call_next: Callable,
    ) -> Response:
        """
        Log request and response.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response
        """
        import logging
        logger = logging.getLogger(__name__)

        start_time = time.time()

        # Log request
        logger.log(
            getattr(logging, self.log_level),
            f"Request: {request.method} {request.url.path}",
        )

        # Process request
        try:
            response = await call_next(request)
            duration = time.time() - start_time

            # Log response
            logger.log(
                getattr(logging, self.log_level),
                f"Response: {response.status_code} - {duration:.3f}s",
            )

            return response  # type: ignore[no-any-return]

        except Exception as e:
            duration = time.time() - start_time

            # Log error
            logger.error(
                f"Error: {request.method} {request.url.path} - "
                f"{str(e)} - {duration:.3f}s"
            )

            # Re-raise exception
            raise


class MetricsMiddleware(BaseHTTPMiddleware):
    """
    Middleware for exposing metrics endpoint.

    Provides /metrics endpoint for Prometheus scraping.
    """

    def __init__(self, app: ASGIApp, metrics_path: str = "/metrics"):
        """
        Initialize metrics middleware.

        Args:
            app: ASGI application
            metrics_path: Path for metrics endpoint
        """
        super().__init__(app)
        self.metrics_path = metrics_path
        self.prometheus_metrics = get_prometheus_metrics()

    async def dispatch(
        self,
        request: Request,
        call_next: Callable,
    ) -> Response:
        """
        Handle metrics endpoint.

        Args:
            request: Incoming request
            call_next: Next middleware/handler

        Returns:
            Response
        """
        # Check if this is a metrics request
        if request.url.path == self.metrics_path:
            from fastapi.responses import Response

            metrics_data = self.prometheus_metrics.export_metrics()
            content_type = self.prometheus_metrics.get_content_type()

            return Response(
                content=metrics_data,
                media_type=content_type,
            )

        # Pass through other requests
        return await call_next(request)  # type: ignore[no-any-return]


def setup_monitoring_middleware(app, enable_logging: bool = True):
    """
    Set up all monitoring middleware.

    Args:
        app: FastAPI application
        enable_logging: Whether to enable request logging

    Returns:
        Modified application
    """
    # Add monitoring middleware (first, so it captures everything)
    app.add_middleware(MonitoringMiddleware)

    # Add request logging middleware if enabled
    if enable_logging:
        app.add_middleware(RequestLoggingMiddleware, log_level="INFO")

    # Add metrics endpoint middleware (last, so it doesn't interfere)
    app.add_middleware(MetricsMiddleware, metrics_path="/metrics")

    return app
