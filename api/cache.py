"""
Two-level cache: Redis (when available) with automatic in-memory fallback.

Usage
-----
    from api.cache import cache

    hit, data = cache.get("my-key")
    if not hit:
        data = expensive_computation()
        cache.set("my-key", data, ttl=3600)

The `cache` singleton is created once at import time.  If Redis is not
reachable the module silently falls back to a TTL-aware dict.
"""

import json
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

# ── In-memory fallback ─────────────────────────────────────────────────────────

class _MemoryCache:
    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> tuple[bool, Any]:
        entry = self._store.get(key)
        if entry is None:
            return False, None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            del self._store[key]
            return False, None
        return True, value

    def set(self, key: str, value: Any, ttl: int) -> None:
        self._store[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        self._store.clear()


# ── Public Cache facade ────────────────────────────────────────────────────────

class Cache:
    """
    Wraps Redis (preferred) or falls back to _MemoryCache.

    Both backends expose the same (hit: bool, value: Any) get() contract
    and a set(key, value, ttl) write.
    """

    def __init__(self) -> None:
        self._memory = _MemoryCache()
        self._redis = None
        self._backend = "memory"
        try:
            import redis  # type: ignore[import]
            r = redis.Redis(host="localhost", port=6379, socket_connect_timeout=1)
            r.ping()
            self._redis = r
            self._backend = "redis"
            logger.info("Cache: Redis connected on localhost:6379")
        except Exception:
            logger.info("Cache: Redis unavailable — using in-memory fallback")

    @property
    def backend(self) -> str:
        return self._backend

    def get(self, key: str) -> tuple[bool, Any]:
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                if raw is not None:
                    return True, json.loads(raw)
                return False, None
            except Exception as exc:
                logger.warning("Redis get failed (%s), falling back to memory", exc)

        return self._memory.get(key)

    def set(self, key: str, value: Any, ttl: int) -> None:
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl, json.dumps(value, default=str))
                return
            except Exception as exc:
                logger.warning("Redis set failed (%s), falling back to memory", exc)

        self._memory.set(key, value, ttl)

    def clear(self) -> None:
        self._memory.clear()


# Singleton — import this everywhere
cache = Cache()
