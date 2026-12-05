"""
NeuralHire — Lightweight in-memory rate limiting + short IP blocks.
Fine for single-process / FYP deploys. Resets on process restart.
"""
from __future__ import annotations

import time
from collections import defaultdict
from threading import Lock

from fastapi import HTTPException, Request, status


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._blocked_until: dict[str, float] = {}
        self._lock = Lock()

    def clear(self, prefix: str | None = None) -> None:
        """Clear hit counters / blocks. If prefix given, only matching keys."""
        with self._lock:
            if not prefix:
                self._hits.clear()
                self._blocked_until.clear()
                return
            for store in (self._hits, self._blocked_until):
                for key in list(store.keys()):
                    if key.startswith(prefix):
                        store.pop(key, None)

    def _prune(self, key: str, window_sec: int, now: float) -> None:
        cutoff = now - window_sec
        self._hits[key] = [t for t in self._hits[key] if t >= cutoff]

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            until = self._blocked_until.get(key)
            if not until:
                return False
            if time.time() >= until:
                self._blocked_until.pop(key, None)
                return False
            return True

    def block(self, key: str, seconds: int) -> None:
        with self._lock:
            self._blocked_until[key] = time.time() + max(1, seconds)

    def check(
        self,
        key: str,
        *,
        limit: int,
        window_sec: int,
        block_sec: int = 0,
        detail: str = "Too many requests. Please try again later.",
        record: bool = True,
    ) -> None:
        """
        Raise HTTP 429 if over limit or currently blocked.
        Set record=False to only check without counting this attempt.
        """
        now = time.time()
        with self._lock:
            until = self._blocked_until.get(key)
            if until and now < until:
                retry = int(until - now)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"{detail} Retry in {retry}s.",
                    headers={"Retry-After": str(max(1, retry))},
                )
            if until and now >= until:
                self._blocked_until.pop(key, None)

            self._prune(key, window_sec, now)
            if len(self._hits[key]) >= limit:
                if block_sec > 0:
                    self._blocked_until[key] = now + block_sec
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"{detail} Temporarily blocked for {block_sec}s.",
                        headers={"Retry-After": str(block_sec)},
                    )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail,
                    headers={"Retry-After": str(window_sec)},
                )
            if record:
                self._hits[key].append(now)

    def record_hit(
        self,
        key: str,
        *,
        limit: int,
        window_sec: int,
        block_sec: int = 0,
        detail: str = "Too many requests. Please try again later.",
    ) -> None:
        """Count a failed attempt; block if limit reached."""
        now = time.time()
        with self._lock:
            self._prune(key, window_sec, now)
            self._hits[key].append(now)
            if len(self._hits[key]) >= limit and block_sec > 0:
                self._blocked_until[key] = now + block_sec


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"
