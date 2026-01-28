"""
Centralized logging configuration for eco-policy-agent.

This module provides a consistent logging setup across all components.
"""

import logging
import sys
from pathlib import Path
from typing import Any

# Default log format
DEFAULT_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
# Detailed format for debugging
DEBUG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"

# Log levels
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def setup_logging(
    level: str = "INFO",
    log_file: str | Path | None = None,
    format_type: str = "default",
) -> logging.Logger:
    """
    Set up logging for the application.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional path to log file. If not provided, logs to stdout.
        format_type: Format type ("default" or "debug")

    Returns:
        Root logger instance
    """
    # Get root logger
    logger = logging.getLogger()
    logger.setLevel(LOG_LEVELS.get(level.upper(), logging.INFO))

    # Remove existing handlers
    logger.handlers.clear()

    # Choose format
    log_format = DEBUG_FORMAT if format_type == "debug" else DEFAULT_FORMAT
    formatter = logging.Formatter(log_format)

    # Add handler
    if log_file:
        # File handler
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = logging.FileHandler(log_file)
    else:
        # Console handler
        handler = logging.StreamHandler(sys.stdout)

    handler.setFormatter(formatter)
    logger.addHandler(handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger with the specified name.

    Args:
        name: Logger name (typically __name__ of the module)

    Returns:
        Logger instance
    """
    return logging.getLogger(name)


class LoggingContext:
    """
    Context manager for temporary logging configuration changes.

    Example:
        with LoggingContext(level="DEBUG"):
            # Debug logging enabled here
            some_function()
        # Original logging restored here
    """

    def __init__(self, level: str = "DEBUG", handler: logging.Handler | None = None):
        """
        Initialize logging context.

        Args:
            level: Temporary log level
            handler: Optional temporary handler
        """
        self.level = LOG_LEVELS.get(level.upper(), logging.DEBUG)
        self.handler = handler
        self.original_level: int | None = None
        self.original_handlers: list[logging.Handler] = []

    def __enter__(self):
        logger = logging.getLogger()
        self.original_level = logger.level
        self.original_handlers = logger.handlers[:]

        logger.setLevel(self.level if self.level is not None else logging.INFO)
        logger.handlers.clear()

        if self.handler:
            logger.addHandler(self.handler)
        else:
            # Add default console handler
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(logging.Formatter(DEFAULT_FORMAT))
            logger.addHandler(handler)

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        logger = logging.getLogger()
        logger.setLevel(self.original_level if self.original_level is not None else logging.INFO)
        logger.handlers.clear()
        logger.handlers.extend(self.original_handlers)
        return False


def log_function_call(logger: logging.Logger | None = None) -> Any:
    """
    Decorator to log function calls.

    Example:
        @log_function_call()
        def my_function(x, y):
            return x + y
    """
    import functools

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            fn_logger = logger or logging.getLogger(func.__module__)
            fn_logger.debug(f"Calling {func.__name__} with args={args}, kwargs={kwargs}")
            try:
                result = func(*args, **kwargs)
                fn_logger.debug(f"{func.__name__} returned successfully")
                return result
            except Exception as e:
                fn_logger.error(f"{func.__name__} raised {type(e).__name__}: {e}")
                raise

        return wrapper

    return decorator


def log_exception(logger: logging.Logger, message: str, exc_info: bool = True) -> None:
    """
    Log an exception with context.

    Args:
        logger: Logger instance
        message: Error message
        exc_info: Whether to include exception info
    """
    logger.error(message, exc_info=exc_info)
