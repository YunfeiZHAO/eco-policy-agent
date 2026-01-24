"""
Structured logging utilities for eco-policy-agent.

This module provides structured logging with context tracking, performance
monitoring, and formatted output for better observability.
"""

import json
import logging
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Union

# ============================================================================
# Custom Log Levels
# ============================================================================

TRACE_LEVEL_NUM = 5  # More detailed than DEBUG
logging.addLevelName(TRACE_LEVEL_NUM, "TRACE")

def trace(self, msg: str, *args, **kwargs):
    """Log a trace message (more detailed than DEBUG)."""
    if self.isEnabledFor(TRACE_LEVEL_NUM):
        self._log(TRACE_LEVEL_NUM, msg, args, **kwargs)

logging.Logger.trace = trace  # type: ignore


# ============================================================================
# Structured Log Formatters
# ============================================================================

class StructuredFormatter(logging.Formatter):
    """
    Formatter that outputs logs as structured JSON.

    This is useful for log aggregation systems like ELK, Splunk, etc.
    """

    def __init__(
        self,
        service_name: str = "eco-policy-agent",
        include_extra: bool = True,
    ):
        """
        Initialize structured formatter.

        Args:
            service_name: Name of the service
            include_extra: Whether to include extra fields from log records
        """
        super().__init__()
        self.service_name = service_name
        self.include_extra = include_extra

    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record as JSON.

        Args:
            record: Log record to format

        Returns:
            JSON string
        """
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.service_name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]) if record.exc_info[1] else None,
            }

        # Add extra fields
        if self.include_extra and hasattr(record, "extra"):
            log_data.update(getattr(record, "extra", {}))

        return json.dumps(log_data, default=str)


class ColoredFormatter(logging.Formatter):
    """
    Formatter with colored console output.

    Provides color-coded log levels for better terminal readability.
    """

    # ANSI color codes
    COLORS = {
        "TRACE": "\033[37m",      # White/Gray
        "DEBUG": "\033[36m",      # Cyan
        "INFO": "\033[32m",       # Green
        "WARNING": "\033[33m",    # Yellow
        "ERROR": "\033[31m",      # Red
        "CRITICAL": "\033[35m",   # Magenta
    }
    RESET = "\033[0m"

    def __init__(
        self,
        fmt: Optional[str] = None,
        datefmt: Optional[str] = None,
        use_colors: bool = True,
    ):
        """
        Initialize colored formatter.

        Args:
            fmt: Log message format
            datefmt: Date format
            use_colors: Whether to use colors
        """
        if fmt is None:
            fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        super().__init__(fmt=fmt, datefmt=datefmt)
        self.use_colors = use_colors

    def format(self, record: logging.LogRecord) -> str:
        """
        Format with colors.

        Args:
            record: Log record to format

        Returns:
            Formatted string
        """
        if self.use_colors:
            levelname = record.levelname
            if levelname in self.COLORS:
                record.levelname = (
                    f"{self.COLORS[levelname]}{levelname}{self.RESET}"
                )

        result = super().format(record)

        # Reset levelname to avoid color codes propagating
        record.levelname = record.levelname.replace(self.COLORS.get(record.levelname, ""), "").replace(self.RESET, "")

        return result


# ============================================================================
# Context Tracking
# ============================================================================

class LogContext:
    """
    Thread-local context for adding structured data to logs.

    Allows adding contextual information that will be included in all logs
    within a scope (e.g., request_id, user_id, etc.).
    """

    _context: Dict[str, Any] = {}

    @classmethod
    def set(cls, key: str, value: Any) -> None:
        """Set a context value."""
        cls._context[key] = value

    @classmethod
    def get(cls, key: str, default: Any = None) -> Any:
        """Get a context value."""
        return cls._context.get(key, default)

    @classmethod
    def update(cls, data: Dict[str, Any]) -> None:
        """Update context with multiple values."""
        cls._context.update(data)

    @classmethod
    def clear(cls) -> None:
        """Clear all context."""
        cls._context.clear()

    @classmethod
    def get_all(cls) -> Dict[str, Any]:
        """Get all context values."""
        return cls._context.copy()

    @classmethod
    @contextmanager
    def context(cls, **kwargs):
        """
        Context manager for temporary log context.

        Example:
            with LogContext.context(request_id="123"):
                logger.info("Processing request")
        """
        old_context = cls._context.copy()
        cls.update(kwargs)
        try:
            yield
        finally:
            cls._context = old_context


class ContextualFilter(logging.Filter):
    """Filter that adds context to log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Add context to log record."""
        context = LogContext.get_all()
        if context:
            # Store context in record for formatters to use
            if not hasattr(record, "extra"):
                setattr(record, "extra", {})
            getattr(record, "extra", {}).update(context)
        return True


# ============================================================================
# Performance Monitoring
# ============================================================================

@dataclass
class PerformanceMetrics:
    """Performance metrics for an operation."""
    operation: str
    duration_ms: float
    success: bool
    timestamp: str
    metadata: Optional[Dict[str, Any]] = None


class PerformanceLogger:
    """
    Utility for tracking and logging performance metrics.

    Example:
        perf = PerformanceLogger(logger)

        with perf.track("database_query"):
            result = db.query("SELECT * FROM users")
    """

    def __init__(self, logger: Optional[logging.Logger] = None):
        """
        Initialize performance logger.

        Args:
            logger: Logger to use (creates new if not provided)
        """
        self.logger = logger or logging.getLogger(__name__)

    @contextmanager
    def track(
        self,
        operation: str,
        log_level: int = logging.DEBUG,
        include_metadata: bool = False,
    ):
        """
        Context manager to track operation performance.

        Args:
            operation: Name of the operation
            log_level: Log level for metrics
            include_metadata: Whether to include metadata dict

        Yields:
            Dictionary that can be populated with metadata
        """
        start_time = time.time()
        metadata: Dict[str, Any] = {}
        success = True

        try:
            yield metadata
        except Exception as e:
            success = False
            metadata["error"] = str(e)
            metadata["error_type"] = type(e).__name__
            raise
        finally:
            duration_ms = (time.time() - start_time) * 1000

            metrics = PerformanceMetrics(
                operation=operation,
                duration_ms=duration_ms,
                success=success,
                timestamp=datetime.now().isoformat(),
                metadata=metadata if include_metadata and metadata else None,
            )

            self._log_metrics(metrics, log_level)

    def _log_metrics(self, metrics: PerformanceMetrics, level: int) -> None:
        """Log performance metrics."""
        msg = f"Operation '{metrics.operation}' completed"
        if not metrics.success:
            msg += " with errors"

        # Add extra fields for structured logging
        extra = {
            "performance": {
                "operation": metrics.operation,
                "duration_ms": metrics.duration_ms,
                "success": metrics.success,
            }
        }
        if metrics.metadata:
            extra["performance"]["metadata"] = metrics.metadata

        self.logger.log(level, msg, extra=extra)

    def log_function_call(
        self,
        func: Callable,
        *args,
        log_level: int = logging.DEBUG,
        **kwargs
    ):
        """
        Decorator/function wrapper to log function call performance.

        Args:
            func: Function to call
            *args: Positional arguments
            log_level: Log level
            **kwargs: Keyword arguments

        Returns:
            Function result
        """
        operation = f"{func.__module__}.{func.__name__}"

        with self.track(operation, log_level):
            return func(*args, **kwargs)


def log_execution_time(
    operation: Optional[str] = None,
    log_level: int = logging.DEBUG,
):
    """
    Decorator to log function execution time.

    Args:
        operation: Operation name (defaults to function name)
        log_level: Log level to use

    Example:
        @log_execution_time("index_documents")
        def index_documents(paths):
            # ... indexing logic
            pass
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            op_name = operation or f"{func.__module__}.{func.__name__}"
            perf_logger = PerformanceLogger(logging.getLogger(func.__module__))

            with perf_logger.track(op_name, log_level):
                return func(*args, **kwargs)

        return wrapper

    return decorator


# ============================================================================
# Logging Setup
# ============================================================================

def setup_logging(
    level: Union[str, int] = logging.INFO,
    service_name: str = "eco-policy-agent",
    log_file: Optional[Union[str, Path]] = None,
    structured: bool = False,
    colored: bool = True,
) -> None:
    """
    Set up logging for the application.

    Args:
        level: Logging level (name or int)
        service_name: Name of the service
        log_file: Optional file to log to
        structured: Use structured JSON logging
        colored: Use colored console output
    """
    # Convert level name to int if needed
    if isinstance(level, str):
        level = logging.getLevelName(level.upper())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Clear existing handlers
    root_logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)

    if structured:
        console_formatter: logging.Formatter = StructuredFormatter(service_name=service_name)
    else:
        console_formatter = ColoredFormatter(use_colors=colored)

    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # File handler (if specified)
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(level)

        if structured:
            file_formatter: logging.Formatter = StructuredFormatter(service_name=service_name)
        else:
            file_formatter = logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
            )

        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)

    # Add context filter
    context_filter = ContextualFilter()
    root_logger.addFilter(context_filter)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Logger instance
    """
    return logging.getLogger(name)


# ============================================================================
# Convenience Functions
# ============================================================================

def log_exception(
    logger: logging.Logger,
    exception: Exception,
    message: str = "An error occurred",
    level: int = logging.ERROR,
    **context
) -> None:
    """
    Log an exception with context.

    Args:
        logger: Logger to use
        exception: Exception to log
        message: Message to log
        level: Log level
        **context: Additional context to include
    """
    extra = {
        "exception_type": type(exception).__name__,
        "exception_message": str(exception),
        **context
    }

    logger.log(level, message, extra={"extra": extra}, exc_info=exception)


def log_function_entry(
    logger: logging.Logger,
    func_name: str,
    **kwargs
) -> None:
    """Log function entry with parameters."""
    logger.debug(f"Entering {func_name}", extra={"extra": {"params": kwargs}})


def log_function_exit(
    logger: logging.Logger,
    func_name: str,
    result: Optional[Any] = None
) -> None:
    """Log function exit with result."""
    extra: Dict[str, Any] = {}
    if result is not None:
        extra["result_type"] = type(result).__name__
    logger.debug(f"Exiting {func_name}", extra={"extra": extra})
