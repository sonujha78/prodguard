import json
import logging

import redis.asyncio as redis

from app.metrics import CACHE_REQUESTS

log = logging.getLogger("orders-api.cache")


class Cache:
    """Read-through cache. Any Redis failure degrades to a cache miss, never an error."""

    def __init__(self, url: str, ttl: int = 60) -> None:
        self._ttl = ttl
        self._client = (
            redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5) if url else None
        )

    async def get(self, key: str) -> dict | None:
        if self._client is None:
            return None
        try:
            raw = await self._client.get(f"order:{key}")
        except Exception as exc:
            CACHE_REQUESTS.labels("error").inc()
            log.warning("cache unavailable", extra={"error": exc.__class__.__name__})
            return None
        CACHE_REQUESTS.labels("hit" if raw else "miss").inc()
        return json.loads(raw) if raw else None

    async def set(self, key: str, value: dict) -> None:
        if self._client is None:
            return
        try:
            await self._client.set(f"order:{key}", json.dumps(value), ex=self._ttl)
        except Exception as exc:
            log.warning("cache write failed", extra={"error": exc.__class__.__name__})

    async def close(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
