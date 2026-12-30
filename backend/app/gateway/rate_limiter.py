"""Shared rate limiter supporting atomic Redis Lua scripts and thread-safe in-memory fallback."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from app.core.config import get_settings


class RateLimitExceededError(Exception):
    def __init__(self, limit_type: str, retry_after_seconds: int, message: str) -> None:
        super().__init__(message)
        self.limit_type = limit_type
        self.retry_after_seconds = retry_after_seconds


class RateLimitBackendUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class RateLimitCheck:
    key: str
    limit: int
    weight: int = 1
    limit_type: str = "rpm"


class InMemoryRateLimiter:
    """Thread-safe fixed-minute-window and concurrency limiter for single-process / local demo."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[int, int]] = {}
        self._inflight: dict[str, int] = {}

    def check_and_consume(self, checks: list[RateLimitCheck]) -> None:
        now = time.time()
        bucket = int(now // 60)
        retry_after = max(1, 60 - int(now % 60))

        with self._lock:
            # First pass: validate all limits before mutating
            for chk in checks:
                cur_bucket, cur_count = self._windows.get(chk.key, (bucket, 0))
                if cur_bucket != bucket:
                    cur_count = 0
                if cur_count + chk.weight > chk.limit:
                    raise RateLimitExceededError(
                        chk.limit_type,
                        retry_after,
                        f"Rate limit exceeded ({chk.limit_type}: max {chk.limit}/min).",
                    )
            # Second pass: commit increments
            for chk in checks:
                cur_bucket, cur_count = self._windows.get(chk.key, (bucket, 0))
                if cur_bucket != bucket:
                    cur_count = 0
                self._windows[chk.key] = (bucket, cur_count + chk.weight)

    def acquire_concurrency(self, key: str, limit: int) -> None:
        with self._lock:
            cur = self._inflight.get(key, 0)
            if cur >= limit:
                raise RateLimitExceededError(
                    "concurrency",
                    1,
                    f"Maximum concurrent requests ({limit}) exceeded.",
                )
            self._inflight[key] = cur + 1

    def release_concurrency(self, key: str) -> None:
        with self._lock:
            cur = self._inflight.get(key, 0)
            if cur <= 1:
                self._inflight.pop(key, None)
            else:
                self._inflight[key] = cur - 1

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()
            self._inflight.clear()


_MEMORY_LIMITER = InMemoryRateLimiter()
_REDIS_CLIENT = None
_REDIS_INIT_LOCK = threading.Lock()


def _get_redis_client():  # type: ignore[no-untyped-def]
    global _REDIS_CLIENT
    settings = get_settings()
    if not settings.redis_url:
        return None
    if _REDIS_CLIENT is not None:
        return _REDIS_CLIENT
    with _REDIS_INIT_LOCK:
        if _REDIS_CLIENT is not None:
            return _REDIS_CLIENT
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.5)
            client.ping()
            _REDIS_CLIENT = client
            return _REDIS_CLIENT
        except Exception:
            return None


_LUA_WINDOW_SCRIPT = """
local current = tonumber(redis.call('GET', KEYS[1]) or '0')
local weight = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local ttl = tonumber(ARGV[3])
if current + weight > limit then
    return 0
end
local next_val = redis.call('INCRBY', KEYS[1], weight)
if next_val == weight then
    redis.call('EXPIRE', KEYS[1], ttl)
end
return 1
"""


_LUA_MULTI_WINDOW_SCRIPT = """
local count = #KEYS
local ttl = tonumber(ARGV[1])
for i = 1, count do
    local weight = tonumber(ARGV[1 + (i - 1) * 2 + 1])
    local limit = tonumber(ARGV[1 + (i - 1) * 2 + 2])
    local current = tonumber(redis.call('GET', KEYS[i]) or '0')
    if current + weight > limit then
        return i
    end
end
for i = 1, count do
    local weight = tonumber(ARGV[1 + (i - 1) * 2 + 1])
    local next_val = redis.call('INCRBY', KEYS[i], weight)
    if next_val == weight then
        redis.call('EXPIRE', KEYS[i], ttl)
    end
end
return 0
"""


class RateLimiterService:
    """Facade selecting Redis when configured/available, or safe fallback."""

    def check_and_consume(self, checks: list[RateLimitCheck]) -> None:
        settings = get_settings()
        client = _get_redis_client()
        if client is None:
            if settings.redis_url and settings.rate_limit_fail_mode == "fail_closed":
                raise RateLimitBackendUnavailableError("Rate limiting backend (Redis) is unavailable.")
            _MEMORY_LIMITER.check_and_consume(checks)
            return

        if not checks:
            return
        now = time.time()
        bucket = int(now // 60)
        retry_after = max(1, 60 - int(now % 60))
        try:
            script = client.register_script(_LUA_MULTI_WINDOW_SCRIPT)
            redis_keys = [f"qf:rl:{chk.key}:{bucket}" for chk in checks]
            args: list[int] = [65]
            for chk in checks:
                args.extend([chk.weight, chk.limit])
            failed_idx = int(script(keys=redis_keys, args=args))
            if failed_idx > 0:
                failed = checks[failed_idx - 1]
                raise RateLimitExceededError(
                    failed.limit_type,
                    retry_after,
                    f"Rate limit exceeded ({failed.limit_type}: max {failed.limit}/min).",
                )
        except RateLimitExceededError:
            raise
        except Exception:
            if settings.rate_limit_fail_mode == "fail_closed":
                raise RateLimitBackendUnavailableError("Rate limiting backend (Redis) failed.")
            _MEMORY_LIMITER.check_and_consume(checks)

    def acquire_concurrency(self, key: str, limit: int = 8) -> None:
        client = _get_redis_client()
        if client is not None:
            redis_key = f"qf:conc:{key}"
            try:
                cur = int(client.incr(redis_key))
                if cur == 1:
                    client.expire(redis_key, 120)
                if cur > limit:
                    client.decr(redis_key)
                    raise RateLimitExceededError(
                        "concurrency",
                        2,
                        f"Maximum concurrent requests ({limit}) reached.",
                    )
                return
            except RateLimitExceededError:
                raise
            except Exception:
                pass
        _MEMORY_LIMITER.acquire_concurrency(key, limit)

    def release_concurrency(self, key: str) -> None:
        client = _get_redis_client()
        if client is not None:
            redis_key = f"qf:conc:{key}"
            try:
                val = int(client.decr(redis_key))
                if val <= 0:
                    client.delete(redis_key)
                return
            except Exception:
                pass
        _MEMORY_LIMITER.release_concurrency(key)

    def reset_memory(self) -> None:
        _MEMORY_LIMITER.reset()

    def reset_all(self) -> None:
        _MEMORY_LIMITER.reset()
        client = _get_redis_client()
        if client is not None:
            try:
                client.flushdb()
            except Exception:
                pass


rate_limiter = RateLimiterService()
