from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from threading import Lock

from cachetools import TTLCache


class CacheBackend(ABC):
    @abstractmethod
    def get(self, key: str) -> dict | None: ...

    @abstractmethod
    def set(self, key: str, value: dict) -> None: ...


class MemoryCache(CacheBackend):
    def __init__(self, ttl_seconds: int):
        self._cache = TTLCache(maxsize=2048, ttl=ttl_seconds)
        self._lock = Lock()

    def get(self, key: str) -> dict | None:
        with self._lock:
            return self._cache.get(key)

    def set(self, key: str, value: dict) -> None:
        with self._lock:
            self._cache[key] = value


class RedisCache(CacheBackend):
    def __init__(self, url: str, ttl_seconds: int):
        import redis

        self.client = redis.from_url(url, decode_responses=True)
        self.ttl = ttl_seconds

    def get(self, key: str) -> dict | None:
        value = self.client.get(key)
        return json.loads(value) if value else None

    def set(self, key: str, value: dict) -> None:
        self.client.setex(key, self.ttl, json.dumps(value))


def cache_key(request_json: str, prompt_fingerprint: str, deployment: str) -> str:
    raw = f"{request_json}|{prompt_fingerprint}|{deployment}".encode()
    return "uw:" + hashlib.sha256(raw).hexdigest()


class SemanticCacheAdapter:
    """Integration seam for GPTCache; disabled until corpus/privacy review."""

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def get(self, _: str) -> dict | None:
        return None

    def set(self, _: str, __: dict) -> None:
        return None

