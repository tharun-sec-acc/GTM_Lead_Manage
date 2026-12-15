"""Resilience patterns for provider calls.

This module provides circuit breaker and retry patterns to improve
reliability when calling external providers.
"""

from app.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitBreakerOpenError,
    CircuitState,
    get_circuit_breaker,
    reset_all_circuit_breakers,
)

from app.resilience.retry import (
    RetryConfig,
    RetryExhaustedError,
    RetryableCallable,
    make_retryable,
    retry_with_backoff,
)

__all__ = [
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitBreakerOpenError",
    "CircuitState",
    "get_circuit_breaker",
    "reset_all_circuit_breakers",
    "RetryConfig",
    "RetryExhaustedError",
    "RetryableCallable",
    "make_retryable",
    "retry_with_backoff",
]
