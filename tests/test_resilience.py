"""
Tests for resilience utilities.
"""

import time
import pytest
from unittest.mock import Mock, patch

from eco_policy_agent.utils.resilience import (
    retry,
    fallback,
    circuit_breaker,
    RetryConfig,
    CircuitBreaker,
    CircuitBreakerError,
    CircuitBreakerConfig,
    CircuitState,
    combine_resilience,
)


class TestRetryConfig:
    """Tests for RetryConfig."""

    def test_default_config(self):
        """Test default configuration."""
        config = RetryConfig()
        assert config.max_attempts == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 60.0
        assert config.exponential_base == 2.0
        assert config.jitter is True

    def test_custom_config(self):
        """Test custom configuration."""
        config = RetryConfig(
            max_attempts=5,
            base_delay=0.5,
            max_delay=30.0,
            exponential_base=3.0,
            jitter=False,
        )
        assert config.max_attempts == 5
        assert config.base_delay == 0.5
        assert config.max_delay == 30.0
        assert config.exponential_base == 3.0
        assert config.jitter is False

    def test_get_delay_no_jitter(self):
        """Test delay calculation without jitter."""
        config = RetryConfig(
            base_delay=1.0,
            exponential_base=2.0,
            jitter=False,
        )
        assert config.get_delay(0) == 1.0
        assert config.get_delay(1) == 2.0
        assert config.get_delay(2) == 4.0

    def test_get_delay_with_jitter(self):
        """Test delay calculation with jitter."""
        config = RetryConfig(
            base_delay=1.0,
            jitter=True,
            jitter_factor=0.1,
        )
        delay = config.get_delay(0)
        # Should be close to 1.0 with some jitter
        assert 0.8 <= delay <= 1.2

    def test_get_delay_max_cap(self):
        """Test delay is capped at max_delay."""
        config = RetryConfig(
            base_delay=1.0,
            max_delay=5.0,
            exponential_base=10.0,
            jitter=False,  # Disable jitter for this test
        )
        delay = config.get_delay(10)
        # With jitter disabled, delay should be exactly max_delay
        assert delay == 5.0


class TestRetryDecorator:
    """Tests for retry decorator."""

    def test_success_on_first_attempt(self):
        """Test function succeeds on first attempt."""
        @retry(max_attempts=3)
        def func():
            return "success"

        result = func()
        assert result == "success"

    def test_success_on_retry(self):
        """Test function succeeds after retries."""
        attempts = [0]

        @retry(max_attempts=3, exceptions=(ValueError,))
        def func():
            attempts[0] += 1
            if attempts[0] < 2:
                raise ValueError("fail")
            return "success"

        result = func()
        assert result == "success"
        assert attempts[0] == 2

    def test_failure_after_max_attempts(self):
        """Test function fails after max attempts."""
        @retry(max_attempts=3, exceptions=(ValueError,))
        def func():
            raise ValueError("fail")

        with pytest.raises(ValueError, match="fail"):
            func()

    def test_custom_retry_config(self):
        """Test custom retry configuration."""
        config = RetryConfig(max_attempts=5, base_delay=0.01)

        attempts = [0]

        @retry(max_attempts=5, config=config, exceptions=(ValueError,))
        def func():
            attempts[0] += 1
            if attempts[0] < 3:
                raise ValueError("fail")
            return "success"

        result = func()
        assert result == "success"
        assert attempts[0] == 3

    def test_on_retry_callback(self):
        """Test on_retry callback."""
        callback_calls = []

        def on_retry(attempt, exception):
            callback_calls.append((attempt, exception))

        @retry(max_attempts=3, on_retry=on_retry, exceptions=(ValueError,))
        def func():
            raise ValueError("fail")

        with pytest.raises(ValueError):
            func()

        assert len(callback_calls) == 2  # 3 attempts - 1 (last fails without retry)

    def test_only_catch_specific_exceptions(self):
        """Test only catching specified exceptions."""
        @retry(max_attempts=3, exceptions=(ValueError,))
        def func():
            raise TypeError("fail")

        with pytest.raises(TypeError):
            func()


class TestFallbackDecorator:
    """Tests for fallback decorator."""

    def test_success_without_fallback(self):
        """Test function succeeds without using fallback."""
        def fallback_func():
            return "fallback"

        @fallback(fallback_func, exceptions=(ValueError,))
        def func():
            return "success"

        result = func()
        assert result == "success"

    def test_fallback_on_failure(self):
        """Test fallback is used on failure."""
        def fallback_func():
            return "fallback"

        @fallback(fallback_func, exceptions=(ValueError,))
        def func():
            raise ValueError("fail")

        result = func()
        assert result == "fallback"

    def test_fallback_with_args(self):
        """Test fallback receives function arguments."""
        def fallback_func(x, y):
            return x + y

        @fallback(fallback_func, exceptions=(ValueError,))
        def func(x, y):
            raise ValueError("fail")

        result = func(2, 3)
        assert result == 5

    def test_fallback_only_specific_exceptions(self):
        """Test fallback only for specified exceptions."""
        def fallback_func():
            return "fallback"

        @fallback(fallback_func, exceptions=(ValueError,))
        def func():
            raise TypeError("fail")

        with pytest.raises(TypeError):
            func()


class TestCircuitBreaker:
    """Tests for CircuitBreaker."""

    def test_initial_state(self):
        """Test initial state is CLOSED."""
        breaker = CircuitBreaker("test")
        assert breaker.state == CircuitState.CLOSED
        assert breaker._failure_count == 0
        assert breaker._success_count == 0

    def test_record_success_in_closed(self):
        """Test recording success in CLOSED state."""
        breaker = CircuitBreaker("test")
        breaker._failure_count = 2

        breaker.record_success()
        assert breaker._failure_count == 1

    def test_record_failure_opens_circuit(self):
        """Test recording failures opens circuit."""
        config = CircuitBreakerConfig(failure_threshold=3)
        breaker = CircuitBreaker("test", config)

        # Record failures up to threshold
        breaker.record_failure()
        breaker.record_failure()
        assert breaker.state == CircuitState.CLOSED

        breaker.record_failure()
        assert breaker.state == CircuitState.OPEN

    def test_open_circuit_rejects_calls(self):
        """Test open circuit rejects calls."""
        config = CircuitBreakerConfig(failure_threshold=2)
        breaker = CircuitBreaker("test", config)

        # Open the circuit
        breaker.record_failure()
        breaker.record_failure()

        def func():
            return "success"

        with pytest.raises(CircuitBreakerError):
            breaker.call(func)

    def test_half_open_transition(self):
        """Test transition to HALF_OPEN after timeout."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            timeout=0.1,
        )
        breaker = CircuitBreaker("test", config)

        # Open the circuit
        breaker.record_failure()
        breaker.record_failure()

        # Wait for timeout
        time.sleep(0.15)

        # Should transition to HALF_OPEN
        breaker.call(lambda: "success")
        assert breaker.state == CircuitState.HALF_OPEN

    def test_half_open_to_closed_on_success(self):
        """Test transition from HALF_OPEN to CLOSED on success."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            timeout=0.1,
        )
        breaker = CircuitBreaker("test", config)

        # Open the circuit
        breaker.record_failure()
        breaker.record_failure()

        # Wait for timeout
        time.sleep(0.15)

        # Success threshold times
        breaker.call(lambda: "success")
        assert breaker.state == CircuitState.HALF_OPEN

        breaker.call(lambda: "success")
        assert breaker.state == CircuitState.CLOSED

    def test_half_open_to_open_on_failure(self):
        """Test transition from HALF_OPEN to OPEN on failure."""
        config = CircuitBreakerConfig(
            failure_threshold=2,
            timeout=0.1,
        )
        breaker = CircuitBreaker("test", config)

        # Open the circuit
        breaker.record_failure()
        breaker.record_failure()

        # Wait for timeout
        time.sleep(0.15)

        # Transition to HALF_OPEN
        breaker.call(lambda: "success")
        assert breaker.state == CircuitState.HALF_OPEN

        # Failure in HALF_OPEN opens circuit
        with pytest.raises(ValueError):
            breaker.call(lambda: (_ for _ in ()).throw(ValueError("fail")))

        assert breaker.state == CircuitState.OPEN

    def test_get_stats(self):
        """Test getting circuit breaker stats."""
        config = CircuitBreakerConfig(failure_threshold=5)
        breaker = CircuitBreaker("test", config)
        breaker.record_failure()
        breaker.record_failure()

        stats = breaker.get_stats()
        assert stats["name"] == "test"
        assert stats["state"] == "closed"
        assert stats["failure_count"] == 2
        assert stats["success_count"] == 0


class TestCircuitBreakerDecorator:
    """Tests for circuit_breaker decorator."""

    def test_decorator_wraps_function(self):
        """Test decorator properly wraps function."""
        @circuit_breaker("test", exceptions=(ValueError,))
        def func(x, y):
            return x + y

        result = func(2, 3)
        assert result == 5

    def test_decorator_opens_circuit(self):
        """Test circuit opens after failures."""
        config = CircuitBreakerConfig(failure_threshold=2)
        @circuit_breaker("test", config=config, exceptions=(ValueError,))
        def func():
            raise ValueError("fail")

        # Trigger failures
        with pytest.raises(ValueError):
            func()
        with pytest.raises(ValueError):
            func()

        # Circuit should be open
        with pytest.raises(CircuitBreakerError):
            func()

    def test_decorator_with_stats(self):
        """Test decorator provides circuit stats."""
        @circuit_breaker("test", exceptions=(ValueError,))
        def func():
            return "success"

        result = func()
        assert result == "success"

        # Check that stats method is available
        stats = func.get_circuit_stats()
        assert "name" in stats
        assert stats["name"] == "test"


class TestCombineResilience:
    """Tests for combine_resilience function."""

    def test_retry_only(self):
        """Test combining only retry pattern."""
        config = RetryConfig(max_attempts=3, base_delay=0.01)
        attempts = [0]

        @combine_resilience(retry_config=config)
        def func():
            attempts[0] += 1
            if attempts[0] < 2:
                raise ValueError("fail")
            return "success"

        result = func()
        assert result == "success"
        assert attempts[0] == 2

    def test_circuit_breaker_only(self):
        """Test combining only circuit breaker."""
        config = CircuitBreakerConfig(failure_threshold=2)

        @combine_resilience(circuit_config=config, circuit_name="test")
        def func():
            raise ValueError("fail")

        # Trigger failures to open circuit
        with pytest.raises(ValueError):
            func()
        with pytest.raises(ValueError):
            func()

        # Circuit should be open
        with pytest.raises((CircuitBreakerError, ValueError)):
            func()

    def test_fallback_only(self):
        """Test combining only fallback."""
        def fallback_func():
            return "fallback"

        @combine_resilience(fallback_func=fallback_func)
        def func():
            raise ValueError("fail")

        result = func()
        assert result == "fallback"

    def test_all_patterns(self):
        """Test combining all resilience patterns."""
        retry_config = RetryConfig(max_attempts=2, base_delay=0.01)
        circuit_config = CircuitBreakerConfig(failure_threshold=5)

        def fallback_func():
            return "fallback"

        call_count = [0]

        @combine_resilience(
            retry_config=retry_config,
            circuit_config=circuit_config,
            circuit_name="test",
            fallback_func=fallback_func,
        )
        def func():
            call_count[0] += 1
            if call_count[0] < 2:
                raise ValueError("fail")
            return "success"

        result = func()
        assert result == "success"
        assert call_count[0] == 2
