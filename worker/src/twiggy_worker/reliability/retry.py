"""Bounded exponential backoff retry helpers."""

import asyncio
from collections.abc import Awaitable, Callable


def compute_backoff_seconds(
    attempt: int,
    *,
    base_seconds: float = 0.5,
    cap_seconds: float = 10.0,
) -> float:
    """Return bounded exponential delay for a 1-based retry attempt."""
    if attempt <= 0:
        return 0.0
    return float(min(cap_seconds, base_seconds * (2 ** (attempt - 1))))


async def retry_async[T](
    operation: Callable[[], Awaitable[T]],
    *,
    max_attempts: int = 3,
    base_seconds: float = 0.5,
    cap_seconds: float = 10.0,
) -> T:
    """Run an async operation with bounded exponential backoff."""
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return await operation()
        except Exception as exc:
            last_error = exc
            if attempt >= max_attempts:
                break
            await asyncio.sleep(
                compute_backoff_seconds(
                    attempt,
                    base_seconds=base_seconds,
                    cap_seconds=cap_seconds,
                )
            )
    assert last_error is not None
    raise last_error
