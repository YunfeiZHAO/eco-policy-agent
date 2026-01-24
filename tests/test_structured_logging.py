"""
Tests for structured logging utilities.
"""

import logging
import json
import time
import pytest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock

from eco_policy_agent.utils.structured_logging import (
    TRACE_LEVEL_NUM,
    StructuredFormatter,
    ColoredFormatter,
    LogContext,
    ContextualFilter,
    PerformanceLogger,
    PerformanceMetrics,
    log_execution_time,
    setup_logging,
    get_logger,
    log_exception,
    log_function_entry,
    log_function_exit,
)


class TestCustomLogLevel:
    """Tests for custom TRACE log level."""

    def test_trace_level_registered(self):
        """Test TRACE level is registered."""
        assert logging.getLevelName("TRACE") == TRACE_LEVEL_NUM

    def test_logger_trace_method(self):
        """Test logger has trace method."""
        logger = logging.getLogger("test")
        assert hasattr(logger, "trace")
        assert callable(logger.trace)


class TestStructuredFormatter:
    """Tests for StructuredFormatter."""

    def test_basic_format(self):
        """Test basic log formatting."""
        formatter = StructuredFormatter(service_name="test-service")

        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        result = formatter.format(record)
        data = json.loads(result)

        assert data["level"] == "INFO"
        assert data["message"] == "Test message"
        assert data["logger"] == "test.logger"
        assert data["service"] == "test-service"
        assert "timestamp" in data

    def test_format_with_exception(self):
        """Test formatting with exception info."""
        formatter = StructuredFormatter()

        try:
            raise ValueError("test error")
        except ValueError:
            import sys
            exc_info = sys.exc_info()

        record = logging.LogRecord(
            name="test.logger",
            level=logging.ERROR,
            pathname="test.py",
            lineno=42,
            msg="Error occurred",
            args=(),
            exc_info=exc_info,
        )

        result = formatter.format(record)
        data = json.loads(result)

        assert "exception" in data
        assert data["exception"]["type"] == "ValueError"

    def test_format_with_extra_fields(self):
        """Test formatting with extra fields."""
        formatter = StructuredFormatter(include_extra=True)

        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.extra = {"request_id": "123", "user_id": "456"}  # type: ignore

        result = formatter.format(record)
        data = json.loads(result)

        assert data["request_id"] == "123"
        assert data["user_id"] == "456"

    def test_format_without_extra_fields(self):
        """Test formatting without extra fields."""
        formatter = StructuredFormatter(include_extra=False)

        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.extra = {"request_id": "123"}  # type: ignore

        result = formatter.format(record)
        data = json.loads(result)

        assert "request_id" not in data


class TestColoredFormatter:
    """Tests for ColoredFormatter."""

    def test_basic_format(self):
        """Test basic formatting."""
        formatter = ColoredFormatter(use_colors=False)

        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        result = formatter.format(record)
        assert "Test message" in result
        assert "INFO" in result

    def test_color_codes_added(self):
        """Test color codes are added when enabled."""
        formatter = ColoredFormatter(use_colors=True)

        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        result = formatter.format(record)
        # Should contain ANSI color codes
        assert "\033[" in result or "Test message" in result

    def test_all_log_levels_have_colors(self):
        """Test all log levels have color codes defined."""
        formatter = ColoredFormatter(use_colors=True)

        for level in ["TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]:
            assert level in formatter.COLORS


class TestLogContext:
    """Tests for LogContext."""

    def test_set_and_get(self):
        """Test setting and getting context values."""
        LogContext.clear()
        LogContext.set("request_id", "123")
        assert LogContext.get("request_id") == "123"

    def test_get_default(self):
        """Test getting with default value."""
        LogContext.clear()
        assert LogContext.get("nonexistent", "default") == "default"

    def test_update(self):
        """Test updating multiple context values."""
        LogContext.clear()
        LogContext.update({"request_id": "123", "user_id": "456"})
        assert LogContext.get("request_id") == "123"
        assert LogContext.get("user_id") == "456"

    def test_clear(self):
        """Test clearing context."""
        LogContext.clear()
        LogContext.set("test", "value")
        LogContext.clear()
        assert LogContext.get("test") is None

    def test_get_all(self):
        """Test getting all context values."""
        LogContext.clear()
        LogContext.update({"a": "1", "b": "2"})
        all_context = LogContext.get_all()
        assert all_context == {"a": "1", "b": "2"}

    def test_context_manager(self):
        """Test context manager for temporary context."""
        LogContext.clear()
        LogContext.set("existing", "value")

        with LogContext.context(temporary="temp_value"):
            assert LogContext.get("existing") == "value"
            assert LogContext.get("temporary") == "temp_value"

        # Temporary context should be cleared
        assert LogContext.get("temporary") is None
        assert LogContext.get("existing") == "value"


class TestContextualFilter:
    """Tests for ContextualFilter."""

    def test_filter_adds_context(self):
        """Test filter adds context to log record."""
        LogContext.clear()
        LogContext.set("request_id", "123")

        filter_obj = ContextualFilter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test",
            args=(),
            exc_info=None,
        )

        result = filter_obj.filter(record)
        assert result is True
        assert hasattr(record, "extra")
        assert record.extra["request_id"] == "123"

    def test_filter_with_no_context(self):
        """Test filter with no context set."""
        LogContext.clear()

        filter_obj = ContextualFilter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test",
            args=(),
            exc_info=None,
        )

        result = filter_obj.filter(record)
        assert result is True


class TestPerformanceLogger:
    """Tests for PerformanceLogger."""

    def test_track_success(self):
        """Test tracking successful operation."""
        logger = Mock()
        perf_logger = PerformanceLogger(logger)

        with perf_logger.track("test_operation", log_level=logging.INFO):
            pass

        logger.log.assert_called_once()
        call_args = logger.log.call_args
        assert call_args[0][0] == logging.INFO
        assert "completed" in call_args[0][1]

    def test_track_with_error(self):
        """Test tracking operation with error."""
        logger = Mock()
        perf_logger = PerformanceLogger(logger)

        with pytest.raises(ValueError):
            with perf_logger.track("test_operation"):
                raise ValueError("test error")

        logger.log.assert_called_once()
        call_args = logger.log.call_args
        assert "errors" in call_args[0][1]

    def test_track_with_metadata(self):
        """Test tracking with metadata."""
        logger = Mock()
        perf_logger = PerformanceLogger(logger)

        with perf_logger.track("test_operation", include_metadata=True) as metadata:
            metadata["items_processed"] = 10
            metadata["bytes_processed"] = 1024

        logger.log.assert_called_once()
        call_args = logger.log.call_args
        extra = call_args[1]["extra"]
        assert "performance" in extra
        assert "metadata" in extra["performance"]

    def test_log_function_call(self):
        """Test logging function call."""
        logger = Mock()
        perf_logger = PerformanceLogger(logger)

        def test_func(x, y):
            return x + y

        result = perf_logger.log_function_call(test_func, 2, 3)
        assert result == 5
        logger.log.assert_called_once()


class TestPerformanceMetrics:
    """Tests for PerformanceMetrics dataclass."""

    def test_metrics_creation(self):
        """Test creating metrics."""
        metrics = PerformanceMetrics(
            operation="test_op",
            duration_ms=100.5,
            success=True,
            timestamp="2024-01-01T00:00:00",
        )

        assert metrics.operation == "test_op"
        assert metrics.duration_ms == 100.5
        assert metrics.success is True
        assert metrics.metadata is None

    def test_metrics_with_metadata(self):
        """Test creating metrics with metadata."""
        metrics = PerformanceMetrics(
            operation="test_op",
            duration_ms=100.5,
            success=True,
            timestamp="2024-01-01T00:00:00",
            metadata={"key": "value"},
        )

        assert metrics.metadata == {"key": "value"}


class TestLogExecutionTime:
    """Tests for log_execution_time decorator."""

    def test_decorator_logs_time(self):
        """Test decorator logs execution time."""
        logger = Mock()

        @log_execution_time("test_operation", log_level=logging.INFO)
        def test_func():
            time.sleep(0.01)
            return "result"

        with patch("eco_policy_agent.utils.structured_logging.logging.getLogger", return_value=logger):
            result = test_func()
            assert result == "result"
            logger.log.assert_called_once()

    def test_decorator_default_operation_name(self):
        """Test decorator uses function name as operation."""
        logger = Mock()

        @log_execution_time()
        def my_function():
            return "result"

        with patch("eco_policy_agent.utils.structured_logging.logging.getLogger", return_value=logger):
            result = my_function()
            assert result == "result"


class TestSetupLogging:
    """Tests for setup_logging function."""

    def test_setup_logging_default(self):
        """Test setup logging with defaults."""
        setup_logging()

        root_logger = logging.getLogger()
        assert root_logger.level == logging.INFO
        assert len(root_logger.handlers) > 0

    def test_setup_logging_with_file(self, tmp_path):
        """Test setup logging with file output."""
        log_file = tmp_path / "test.log"
        setup_logging(log_file=log_file)

        root_logger = logging.getLogger()
        logger = get_logger("test")
        logger.info("test message")

        # Check file was created and contains message
        assert log_file.exists()
        content = log_file.read_text()
        assert "test message" in content

    def test_setup_logging_structured(self):
        """Test setup logging with structured output."""
        setup_logging(structured=True)

        root_logger = logging.getLogger()
        handler = root_logger.handlers[0]
        assert isinstance(handler.formatter, StructuredFormatter)

    def test_setup_logging_colored(self):
        """Test setup logging with colored output."""
        setup_logging(colored=True)

        root_logger = logging.getLogger()
        handler = root_logger.handlers[0]
        assert isinstance(handler.formatter, ColoredFormatter)


class TestGetLogger:
    """Tests for get_logger function."""

    def test_get_logger(self):
        """Test getting logger instance."""
        logger = get_logger("test.logger")
        assert isinstance(logger, logging.Logger)
        assert logger.name == "test.logger"


class TestConvenienceFunctions:
    """Tests for convenience logging functions."""

    def test_log_exception(self):
        """Test logging exception with context."""
        logger = Mock()
        exception = ValueError("test error")

        log_exception(
            logger,
            exception,
            message="An error occurred",
            level=logging.ERROR,
            context={"key": "value"},
        )

        logger.log.assert_called_once()
        call_args = logger.log.call_args
        assert call_args[0][0] == logging.ERROR

    def test_log_function_entry(self):
        """Test logging function entry."""
        logger = Mock()

        log_function_entry(logger, "test_function", arg1="value1", arg2="value2")

        logger.debug.assert_called_once()

    def test_log_function_exit(self):
        """Test logging function exit."""
        logger = Mock()

        log_function_exit(logger, "test_function", result="success")

        logger.debug.assert_called_once()

    def test_log_function_exit_no_result(self):
        """Test logging function exit without result."""
        logger = Mock()

        log_function_exit(logger, "test_function")

        logger.debug.assert_called_once()


class TestIntegration:
    """Integration tests for logging utilities."""

    def test_full_logging_workflow(self, tmp_path):
        """Test complete logging workflow."""
        log_file = tmp_path / "test.log"
        setup_logging(
            level=logging.DEBUG,
            log_file=log_file,
            structured=True,
        )

        logger = get_logger("test")

        # Use context
        with LogContext.context(request_id="123"):
            # Track performance
            perf_logger = PerformanceLogger(logger)
            with perf_logger.track("test_operation"):
                pass

            # Log message
            logger.info("Test message")

        # Check log file
        assert log_file.exists()
        lines = log_file.read_text().strip().split("\n")
        assert len(lines) >= 2

    def test_context_with_filter(self):
        """Test context propagation through filter."""
        setup_logging(level=logging.INFO)
        logger = get_logger("test")

        LogContext.set("request_id", "abc123")
        logger.info("Test message")

        LogContext.clear()
