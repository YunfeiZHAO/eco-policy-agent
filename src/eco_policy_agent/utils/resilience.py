"""
Resilience utilities for handling failures and retries.

This module provides decorators and utilities for making operations more resilient
to transient failures, with support for retries, circuit breaking, and fallbacks.
"""

import functools
import logging
import random
import time
from dataclasses import dataclass
from enum import Enum
from typing import (
    Any,
    Callable,
    Optional,
    ParamSpec,
    Tuple,
    Type,
    TypeVar,
    Union,
)

from eco_policy_agent.exceptions import EcoPolicyAgentError

logger = logging.getLogger(__name__)

P = ParamSpec("P")
T = TypeVar("T")


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class RetryConfig:
    """Configuration for retry behavior."""
    max_attempts: int = 3
    base_delay: float = 1.0  # Base delay in seconds
    max_delay: float = 60.0  # Maximum delay in seconds
    exponential_base: float = 2.0  # Exponential backoff base
    jitter: bool = True  # Add random jitter to delays
    jitter_factor: float = 0.1  # Jitter as fraction of delay

    def get_delay(self, attempt: int) -> float:
        """
        Calculate delay for a given attempt.

        Args:
            attempt: Attempt number (0-indexed)

        Returns:
            Delay in seconds
        """
        delay = min(
            self.base_delay * (self.exponential_base ** attempt),
            self.max_delay
        )
        if self.jitter:
            jitter_range = delay * self.jitter_factor
            delay += random.uniform(-jitter_range, jitter_range)
        return max(0, delay)


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker behavior."""
    failure_threshold: int = 5  # Failures before opening
    success_threshold: int = 2  # Successes to close from half-open
    timeout: float = 60.0  # Seconds to wait before half-open
    window_size: int = 100  # Rolling window size for metrics


class CircuitBreakerError(EcoPolicyAgentError):
    """Raised when circuit breaker is open."""
    pass


def retry(
    max_attempts: int = 3,
    exceptions: Union[Type[Exception], Tuple[Type[Exception], ...]] = Exception,
    config: Optional[RetryConfig] = None,
    on_retry: Optional[Callable[[int, Exception], None]] = None,
):
    """
    Decorator to retry a function on failure.

    Args:
        max_attempts: Maximum number of attempts (including initial)
        exceptions: Exception types to catch and retry
        config: Retry configuration (uses default if not provided)
        on_retry: Optional callback called on each retry (attempt, exception)

    Returns:
        Decorated function with retry logic

    Example:
        @retry(max_attempts=3, exceptions=(ConnectionError, TimeoutError))
        def fetch_data(url):
            return requests.get(url)
    """
    if config is None:
        config = RetryConfig(max_attempts=max_attempts)
    else:
        config.max_attempts = max_attempts

    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            last_exception: Optional[Exception] = None

            for attempt in range(config.max_attempts):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == config.max_attempts - 1:
                        # Last attempt failed
                        logger.error(
                            f"Function {func.__name__} failed after {config.max_attempts} attempts: {e}"
                        )
                        raise

                    # Calculate delay and wait
                    delay = config.get_delay(attempt)
                    logger.warning(
                        f"Function {func.__name__} failed (attempt {attempt + 1}/{config.max_attempts}): {e}. "
                        f"Retrying in {delay:.2f}s..."
                    )

                    if on_retry:
                        try:
                            on_retry(attempt + 1, e)
                        except Exception as callback_error:
                            logger.error(f"on_retry callback failed: {callback_error}")

                    time.sleep(delay)

            # Should never reach here, but mypy needs it
            raise last_exception  # type: ignore

        return wrapper

    return decorator


def fallback(
    fallback_func: Callable[..., T],
    exceptions: Union[Type[Exception], Tuple[Type[Exception], ...]] = Exception,
    log_fallback: bool = True,
):
    """
    Decorator to provide fallback value on failure.

    Args:
        fallback_func: Function to call for fallback value
        exceptions: Exception types to catch
        log_fallback: Whether to log when fallback is used

    Returns:
        Decorated function with fallback logic

    Example:
        def get_default():
            return {"default": "value"}

        @fallback(get_default, exceptions=(ConnectionError,))
        def fetch_data(url):
            return requests.get(url).json()
    """
    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except exceptions as e:
                if log_fallback:
                    logger.warning(
                        f"Function {func.__name__} failed: {e}. Using fallback."
                    )
                return fallback_func(*args, **kwargs)

        return wrapper

    return decorator


class CircuitBreaker:
    """
    Circuit breaker to prevent cascading failures.

    The circuit breaker has three states:
    - CLOSED: Normal operation, requests pass through
    - OPEN: Circuit is open, requests fail immediately
    - HALF_OPEN: Testing if service has recovered

    Transitions:
    - CLOSED -> OPEN: When failure threshold is reached
    - OPEN -> HALF_OPEN: After timeout period
    - HALF_OPEN -> CLOSED: When success threshold is reached
    - HALF_OPEN -> OPEN: On any failure
    """

    def __init__(
        self,
        name: str,
        config: Optional[CircuitBreakerConfig] = None,
    ):
        """
        Initialize circuit breaker.

        Args:
            name: Name of the circuit breaker (for logging)
            config: Circuit breaker configuration
        """
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._opened_at: Optional[float] = None

    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self._opened_at is None:
            return False
        return time.time() - self._opened_at >= self.config.timeout

    def _reset_to_closed(self) -> None:
        """Reset circuit breaker to closed state."""
        logger.info(f"Circuit breaker '{self.name}' reset to CLOSED")
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._opened_at = None

    def _open(self) -> None:
        """Open the circuit breaker."""
        logger.warning(
            f"Circuit breaker '{self.name}' opened after "
            f"{self._failure_count} failures"
        )
        self._state = CircuitState.OPEN
        self._opened_at = time.time()

    def _half_open(self) -> None:
        """Transition to half-open state."""
        logger.info(f"Circuit breaker '{self.name}' transitioning to HALF_OPEN")
        self._state = CircuitState.HALF_OPEN
        self._success_count = 0

    def record_success(self) -> None:
        """
        Record a successful operation.

        This should be called after a successful operation protected by the circuit.
        """
        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self.config.success_threshold:
                self._reset_to_closed()
        elif self._state == CircuitState.CLOSED:
            self._failure_count = max(0, self._failure_count - 1)

    def record_failure(self) -> None:
        """
        Record a failed operation.

        This should be called after a failed operation protected by the circuit.
        """
        self._failure_count += 1
        self._last_failure_time = time.time()

        if self._state == CircuitState.HALF_OPEN:
            # Any failure in half-open opens the circuit
            self._open()
        elif self._state == CircuitState.CLOSED:
            if self._failure_count >= self.config.failure_threshold:
                self._open()

    def call(self, func: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        """
        Execute a function through the circuit breaker.

        Args:
            func: Function to execute
            *args: Positional arguments for function
            **kwargs: Keyword arguments for function

        Returns:
            Function result

        Raises:
            CircuitBreakerError: If circuit is open
        """
        if self._state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self._half_open()
            else:
                raise CircuitBreakerError(
                    f"Circuit breaker '{self.name}' is open. "
                    f"Rejecting request to {func.__name__}"
                )

        try:
            result = func(*args, **kwargs)
            self.record_success()
            return result
        except Exception:
            self.record_failure()
            raise

    @property
    def state(self) -> CircuitState:
        """Current circuit state."""
        return self._state

    def get_stats(self) -> dict[str, Any]:
        """
        Get circuit breaker statistics.

        Returns:
            Dictionary with circuit stats
        """
        return {
            "name": self.name,
            "state": self._state.value,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
            "last_failure_time": self._last_failure_time,
            "opened_at": self._opened_at,
        }


def circuit_breaker(
    name: str,
    config: Optional[CircuitBreakerConfig] = None,
    exceptions: Union[Type[Exception], Tuple[Type[Exception], ...]] = Exception,
):
    """
    Decorator to apply circuit breaker to a function.

    Args:
        name: Name of the circuit breaker
        config: Circuit breaker configuration
        exceptions: Exception types that count as failures

    Returns:
        Decorated function with circuit breaker

    Example:
        @circuit_breaker("api", failure_threshold=5, timeout=60)
        def call_external_api():
            return requests.get("https://api.example.com")
    """
    breaker = CircuitBreaker(name, config)

    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            try:
                return breaker.call(func, *args, **kwargs)
            except CircuitBreakerError:
                # Re-raise circuit breaker errors as-is
                raise
            except exceptions:
                # Other exceptions are already handled by breaker.call
                raise

        # Add circuit breaker stats method
        wrapper.get_circuit_stats = breaker.get_stats  # type: ignore
        wrapper.reset_circuit = breaker._reset_to_closed  # type: ignore

        return wrapper

    return decorator


def combine_resilience(
    retry_config: Optional[RetryConfig] = None,
    circuit_config: Optional[CircuitBreakerConfig] = None,
    fallback_func: Optional[Callable[..., T]] = None,
    circuit_name: Optional[str] = None,
):
    """
    Combine multiple resilience patterns.

    Args:
        retry_config: Retry configuration
        circuit_config: Circuit breaker configuration
        fallback_func: Optional fallback function
        circuit_name: Name for circuit breaker (required if circuit_config provided)

    Returns:
        Decorator with combined resilience patterns

    Example:
        @combine_resilience(
            retry_config=RetryConfig(max_attempts=3),
            circuit_config=CircuitBreakerConfig(failure_threshold=5),
            circuit_name="external_api",
            fallback_func=lambda: {"cached": "data"}
        )
        def fetch_data():
            return requests.get("https://api.example.com").json()
    """
    def decorator(func: Callable[P, T]) -> Callable[P, T]:
        # Apply decorators in order: circuit breaker -> retry -> fallback
        decorated = func

        if circuit_config and circuit_name:
            decorated = circuit_breaker(circuit_name, circuit_config)(decorated)

        if retry_config:
            decorated = retry(config=retry_config)(decorated)

        if fallback_func:
            decorated = fallback(fallback_func)(decorated)

        return decorated

    return decorator
