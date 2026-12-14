"""In-memory token-bucket rate limiter."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

_MAX_BUCKETS = 10_000


class RateLimiter:
    """Allow ``capacity`` requests per ``period`` seconds for each key.

    Tokens refill continuously, so short bursts up to ``capacity`` are allowed.
    State lives in memory, which is fine for a single instance of the service.
    """

    def __init__(
        self, capacity: int, period: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.capacity = float(capacity)
        self.rate = capacity / period
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> tuple[bool, float]:
        """Spend one token for ``key``.

        Returns ``(allowed, retry_after_seconds)``.
        """
        now = self._clock()
        with self._lock:
            tokens, last = self._buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            if tokens >= 1:
                self._buckets[key] = (tokens - 1, now)
                allowed, retry_after = True, 0.0
            else:
                self._buckets[key] = (tokens, now)
                allowed, retry_after = False, (1 - tokens) / self.rate
            if len(self._buckets) > _MAX_BUCKETS:
                self._prune(now)
        return allowed, retry_after

    def _prune(self, now: float) -> None:
        full = [
            k
            for k, (tokens, last) in self._buckets.items()
            if tokens + (now - last) * self.rate >= self.capacity
        ]
        for k in full:
            del self._buckets[k]
