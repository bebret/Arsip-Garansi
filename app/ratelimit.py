import threading
import time
from collections import deque


class SlidingWindowLimiter:
    """Rate limit in-memory: cukup untuk satu proses, tanpa dependensi tambahan."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            cutoff = now - self.window
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.limit:
                return False
            bucket.append(now)
            return True


login_limiter = SlidingWindowLimiter(limit=10, window_seconds=60)
ask_limiter = SlidingWindowLimiter(limit=20, window_seconds=60)


def client_key(request) -> str:
    return request.client.host if request.client else "unknown"
