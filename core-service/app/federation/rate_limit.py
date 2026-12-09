"""Pembatas laju sederhana di memori untuk endpoint federasi."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from ..errors import FederationError


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = SlidingWindowLimiter()


def enforce(key: str, limit: int, window_seconds: int) -> None:
    if not rate_limiter.allow(key, limit, window_seconds):
        raise FederationError(
            429,
            "RATE_LIMITED",
            "Terlalu banyak percobaan. Coba lagi nanti.",
        )


def reset_rate_limits() -> None:
    rate_limiter.reset()
