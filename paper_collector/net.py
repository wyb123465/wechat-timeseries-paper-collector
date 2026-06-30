from __future__ import annotations

import time
from typing import Callable, TypeVar

T = TypeVar("T")

DEFAULT_ATTEMPTS = 3
DEFAULT_BACKOFF_SECONDS = 1.0


def fetch_with_retries(
    operation: Callable[[], T],
    *,
    attempts: int = DEFAULT_ATTEMPTS,
    backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
    sleep: Callable[[float], None] | None = None,
    retry_on: tuple[type[BaseException], ...] = (OSError,),
) -> T:
    """Call ``operation`` and retry transient failures with exponential backoff.

    Retries only on ``retry_on`` exceptions (``OSError`` covers ``URLError`` and
    socket timeouts). The delay before the Nth retry is ``backoff_seconds * 2**N``.
    The last exception is re-raised once ``attempts`` is exhausted so callers can
    record the failure as they do today.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    sleeper = sleep or time.sleep
    last_exc: BaseException | None = None
    for attempt in range(attempts):
        try:
            return operation()
        except retry_on as exc:
            last_exc = exc
            if attempt + 1 < attempts:
                sleeper(backoff_seconds * (2**attempt))
    assert last_exc is not None  # unreachable: loop ran at least once
    raise last_exc
