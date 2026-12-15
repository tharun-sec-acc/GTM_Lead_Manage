"""Retry mechanism with exponential backoff for provider resilience.

Implements retry logic with exponential backoff and jitter to handle
transient failures from external providers.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, Callable, TypeVar


T = TypeVar("T")


@dataclass
class RetryConfig:
    max_attempts: int = 3
    initial_delay: float = 1.0  # seconds
    max_delay: float = 60.0  # seconds
    exponential_base: float = 2.0
    jitter: bool = True


class RetryExhaustedError(Exception):
    """Raised when all retry attempts are exhausted."""
    def __init__(self, message: str, last_exception: Exception):
        super().__init__(message)
        self.last_exception = last_exception


def retry_with_backoff(
    func: Callable[..., T],
    config: RetryConfig | None = None,
    *args: Any,
    **kwargs: Any,
) -> T:
    """Execute a function with retry and exponential backoff.

    Args:
        func: Function to execute
        config: Retry configuration
        *args: Positional arguments for func
        **kwargs: Keyword arguments for func

    Returns:
        Result of func

    Raises:
        RetryExhaustedError: If all retry attempts fail
    """
    config = config or RetryConfig()
    last_exception = None

    for attempt in range(config.max_attempts):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            last_exception = e
            if attempt == config.max_attempts - 1:
                # Last attempt failed
                break

            # Calculate delay with exponential backoff
            delay = min(
                config.initial_delay * (config.exponential_base ** attempt),
                config.max_delay
            )

            # Add jitter to prevent thundering herd
            if config.jitter:
                delay = delay * (0.5 + random.random())

            time.sleep(delay)

    raise RetryExhaustedError(
        f"Function failed after {config.max_attempts} attempts",
        last_exception
    )


class RetryableCallable:
    """Wrapper for making functions retryable."""

    def __init__(self, func: Callable[..., T], config: RetryConfig | None = None):
        self.func = func
        self.config = config or RetryConfig()
        self.attempts = 0
        self.last_error = None

    def __call__(self, *args: Any, **kwargs: Any) -> T:
        """Execute the function with retry logic."""
        self.attempts = 0
        self.last_error = None

        for attempt in range(self.config.max_attempts):
            self.attempts = attempt + 1
            try:
                return self.func(*args, **kwargs)
            except Exception as e:
                self.last_error = e
                if attempt == self.config.max_attempts - 1:
                    break

                # Calculate delay
                delay = min(
                    self.config.initial_delay * (self.config.exponential_base ** attempt),
                    self.config.max_delay
                )

                if self.config.jitter:
                    delay = delay * (0.5 + random.random())

                time.sleep(delay)

        raise RetryExhaustedError(
            f"Function failed after {self.config.max_attempts} attempts",
            self.last_error
        )


def make_retryable(func: Callable[..., T], config: RetryConfig | None = None) -> RetryableCallable:
    """Decorator to make a function retryable."""
    return RetryableCallable(func, config)
