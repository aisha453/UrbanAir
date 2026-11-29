from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


# shortcut: in-memory per-process rate limiter for MVP; swap to Redis for multi-worker deployments
class RateLimiter:
    def __init__(self) -> None:
        self._lock = Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._auth_failures: dict[str, tuple[int, float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._auth_failures.clear()

    def check_sliding_window(self, key: str, limit: int, window_sec: int) -> None:
        now = time.monotonic()
        cutoff = now - window_sec
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_sec - (now - q[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def check_auth_backoff(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            entry = self._auth_failures.get(key)
            if not entry:
                return
            _, blocked_until = entry
            if now < blocked_until:
                retry_after = max(1, int(blocked_until - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication failures. Please wait before retrying.",
                    headers={"Retry-After": str(retry_after)},
                )

    def record_auth_failure(self, key: str) -> None:
        free_attempts = _env_int("RATE_LIMIT_AUTH_FAIL_FREE", 3)
        base_sec = _env_int("RATE_LIMIT_AUTH_FAIL_BASE_SEC", 2)
        max_sec = _env_int("RATE_LIMIT_AUTH_FAIL_MAX_SEC", 300)
        now = time.monotonic()
        with self._lock:
            count, _ = self._auth_failures.get(key, (0, 0.0))
            count += 1
            if count < free_attempts:
                blocked_until = 0.0
            else:
                delay = min(max_sec, base_sec * (2 ** (count - free_attempts)))
                blocked_until = now + delay
            self._auth_failures[key] = (count, blocked_until)

    def clear_auth_failures(self, key: str) -> None:
        with self._lock:
            self._auth_failures.pop(key, None)


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    return (request.client.host if request.client else "unknown")[:64]


def limit_public(request: Request) -> None:
    limit = _env_int("RATE_LIMIT_PUBLIC_MAX", 60)
    window = _env_int("RATE_LIMIT_WINDOW_SEC", 60)
    limiter.check_sliding_window(f"pub:{client_ip(request)}", limit, window)


def limit_authenticated(request: Request, uid: str) -> None:
    limit = _env_int("RATE_LIMIT_AUTH_MAX", 30)
    window = _env_int("RATE_LIMIT_WINDOW_SEC", 60)
    limiter.check_sliding_window(f"user:{uid}:{client_ip(request)}", limit, window)
