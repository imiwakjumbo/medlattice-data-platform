"""In-memory login throttle: bounded failed attempts per (username, client) per minute."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_LOCK = threading.Lock()
_FAILURES: dict[tuple[str, str], deque[float]] = defaultdict(deque)
WINDOW_SECONDS = 60.0


def _prune(queue: deque[float], now: float) -> None:
    while queue and queue[0] < now - WINDOW_SECONDS:
        queue.popleft()


def failures(key: tuple[str, str]) -> int:
    now = time.monotonic()
    with _LOCK:
        queue = _FAILURES[key]
        _prune(queue, now)
        return len(queue)


def record_failure(key: tuple[str, str]) -> None:
    now = time.monotonic()
    with _LOCK:
        queue = _FAILURES[key]
        _prune(queue, now)
        queue.append(now)


def reset() -> None:
    with _LOCK:
        _FAILURES.clear()
