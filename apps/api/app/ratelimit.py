"""A small in-memory rate limiter (sliding window).

It lives in the API process, which is right for this app today: one server process. If the API is ever
run as several copies, move the counters to a shared store (for example Redis) so the limits are shared.
"""

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def check(self, key: str, limit: int, window: float, now: float | None = None) -> float | None:
        """Count one use of `key`. Returns None when it is allowed, or how many seconds to wait when it is not.
        A refused attempt is not counted, so waiting the returned time always works."""
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                return max(0.0, window - (now - hits[0]))
            hits.append(now)
            self._sweep(now, window)
            return None

    def _sweep(self, now: float, window: float) -> None:
        """Now and then drop keys that have gone quiet, so the table can't grow forever."""
        if now - self._last_sweep < 300 and len(self._hits) < 20000:
            return
        self._last_sweep = now
        for key in [k for k, h in self._hits.items() if not h or now - h[-1] >= max(window, 86400)]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()
