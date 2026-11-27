"""A small, dependency-free retry decorator with capped exponential backoff and full jitter.

Use it only for operations that are safe to repeat (idempotent reads, PUT with the same
body, requests carrying an idempotency key). For anything larger, the `tenacity` package
offers the same ideas with more options.

    @retry(on=(TimeoutError, ConnectionError), attempts=5, base_delay=0.5, max_delay=10)
    def fetch_rates() -> dict: ...
"""

from __future__ import annotations

import functools
import logging
import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")
log = logging.getLogger(__name__)


class RetryError(Exception):
    """Raised when every attempt failed; the last error is chained as __cause__."""


def retry(
    on: tuple[type[BaseException], ...] = (Exception,),
    attempts: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
    rng: Callable[[], float] = random.random,
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    if attempts < 1:
        raise ValueError("attempts must be >= 1")

    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(fn)
        def wrapper(*args: object, **kwargs: object) -> T:
            for attempt in range(1, attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except on as exc:
                    if attempt == attempts:
                        raise RetryError(f"{fn.__qualname__} failed after {attempts} attempts") from exc
                    # Full jitter: sleep a random time up to the capped exponential delay.
                    delay = rng() * min(max_delay, base_delay * 2 ** (attempt - 1))
                    log.warning(
                        "retrying %s after %s (attempt %d/%d, sleeping %.2fs)",
                        fn.__qualname__,
                        type(exc).__name__,
                        attempt,
                        attempts,
                        delay,
                    )
                    sleep(delay)
            raise AssertionError("unreachable")  # pragma: no cover

        return wrapper

    return decorator
