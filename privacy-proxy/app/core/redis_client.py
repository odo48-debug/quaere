"""Cliente Redis asíncrono con fallback en cascada:

1. Redis real (PP_REDIS_URL) si responde.
2. `fakeredis` (aioredis en memoria) si no hay instancia levantada.
3. `MemoryRedis` mínimo propio como última red de seguridad.

Así el servicio arranca en local/testing sin infraestructura, manteniendo
la misma interfaz de comandos usada por el vault y el metering.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .config import get_settings
from .logging import get_logger

logger = get_logger(__name__)


class MemoryRedis:
    """Redis en memoria mínimo (GET/SETEX/DEL/INCR/EXPIRE/HINCRBY/HGETALL/TTL/PING).

    Solo implementa los comandos que usa Privacy Proxy; existe para que el
    vault funcione incluso sin `fakeredis` instalado.
    """

    def __init__(self) -> None:
        self._data: Dict[str, str] = {}
        self._hashes: Dict[str, Dict[str, Any]] = {}
        self._lists: Dict[str, list[str]] = {}
        self._expires: Dict[str, float] = {}

    def _expired(self, key: str) -> bool:
        exp = self._expires.get(key)
        if exp is not None and exp <= time.monotonic():
            self._data.pop(key, None)
            self._hashes.pop(key, None)
            self._lists.pop(key, None)
            self._expires.pop(key, None)
            return True
        return False

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> Optional[str]:
        if self._expired(key):
            return None
        return self._data.get(key)

    async def setex(self, key: str, ttl: int, value: str) -> bool:
        self._data[key] = value
        self._expires[key] = time.monotonic() + ttl
        return True

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        self._data[key] = value
        if ex:
            self._expires[key] = time.monotonic() + ex
        return True

    async def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if key in self._data or key in self._hashes or key in self._lists:
                removed += 1
            self._data.pop(key, None)
            self._hashes.pop(key, None)
            self._lists.pop(key, None)
            self._expires.pop(key, None)
        return removed

    async def incr(self, key: str) -> int:
        value = int(self._data.get(key, "0")) + 1
        self._data[key] = str(value)
        return value

    async def expire(self, key: str, seconds: int) -> bool:
        self._expires[key] = time.monotonic() + seconds
        return True

    async def ttl(self, key: str) -> int:
        if self._expired(key):
            return -2
        if key not in self._data and key not in self._hashes and key not in self._lists:
            return -2
        exp = self._expires.get(key)
        if exp is None:
            return -1
        return max(0, int(exp - time.monotonic()))

    async def hincrby(self, key: str, field: str, amount: int) -> int:
        bucket = self._hashes.setdefault(key, {})
        bucket[field] = int(bucket.get(field, 0)) + int(amount)
        return bucket[field]

    async def hset(self, key: str, field: str, value: Any) -> int:
        bucket = self._hashes.setdefault(key, {})
        is_new = 0 if field in bucket else 1
        bucket[field] = str(value)
        return is_new

    async def hdel(self, key: str, *fields: str) -> int:
        bucket = self._hashes.get(key)
        if not bucket:
            return 0
        removed = 0
        for field in fields:
            if field in bucket:
                del bucket[field]
                removed += 1
        return removed

    async def hgetall(self, key: str) -> Dict[str, str]:
        if self._expired(key):
            return {}
        return {k: str(v) for k, v in self._hashes.get(key, {}).items()}

    async def lpush(self, key: str, *values: Any) -> int:
        if self._expired(key):
            pass
        lst = self._lists.setdefault(key, [])
        for v in values:
            lst.insert(0, str(v))
        return len(lst)

    async def ltrim(self, key: str, start: int, end: int) -> bool:
        if self._expired(key) or key not in self._lists:
            return True
        lst = self._lists[key]
        stop = len(lst) if end == -1 else end + 1
        self._lists[key] = lst[start:stop]
        return True

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        if self._expired(key) or key not in self._lists:
            return []
        lst = self._lists[key]
        stop = len(lst) if end == -1 else end + 1
        return list(lst[start:stop])

    def pipeline(self) -> "_MemoryPipeline":
        return _MemoryPipeline(self)


class _MemoryPipeline:
    """Pipeline mínimo (HINCRBY/LPUSH/LTRIM/EXPIRE) compatible con redis-py."""

    def __init__(self, store: "MemoryRedis") -> None:
        self._store = store
        self._ops: list = []

    def hincrby(self, key: str, field: str, amount: int) -> "_MemoryPipeline":
        self._ops.append(("hincrby", key, field, amount))
        return self

    def lpush(self, key: str, *values: Any) -> "_MemoryPipeline":
        self._ops.append(("lpush", key, values))
        return self

    def ltrim(self, key: str, start: int, end: int) -> "_MemoryPipeline":
        self._ops.append(("ltrim", key, start, end))
        return self

    def expire(self, key: str, seconds: int) -> "_MemoryPipeline":
        self._ops.append(("expire", key, seconds))
        return self

    async def execute(self) -> list:
        results = []
        for op in self._ops:
            if op[0] == "hincrby":
                results.append(await self._store.hincrby(op[1], op[2], op[3]))
            elif op[0] == "lpush":
                results.append(await self._store.lpush(op[1], *op[2]))
            elif op[0] == "ltrim":
                results.append(await self._store.ltrim(op[1], op[2], op[3]))
            elif op[0] == "expire":
                results.append(await self._store.expire(op[1], op[2]))
        return results


@dataclass
class RedisBackend:
    client: Any
    kind: str  # "redis" | "fakeredis" | "memory"

    async def ping(self) -> bool:
        try:
            return bool(await self.client.ping())
        except Exception:
            return False


_backend: Optional[RedisBackend] = None
_lock = asyncio.Lock()


async def get_redis() -> RedisBackend:
    """Devuelve (creando si es necesario) el backend Redis activo."""
    global _backend
    if _backend is not None:
        return _backend
    async with _lock:
        if _backend is not None:
            return _backend
        settings = get_settings()

        # 1) Redis real
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            if await asyncio.wait_for(client.ping(), timeout=1.5):
                _backend = RedisBackend(client=client, kind="redis")
                logger.info("redis.connected", extra={"event_data": {"backend": "redis"}})
                return _backend
            await client.aclose()
        except Exception as exc:
            logger.warning(
                "redis.unavailable",
                extra={"event_data": {"reason": str(exc), "fallback": "fakeredis"}},
            )

        # 2) fakeredis
        try:
            from fakeredis import aioredis as fake_aioredis

            _backend = RedisBackend(
                client=fake_aioredis.FakeRedis(decode_responses=True), kind="fakeredis"
            )
            logger.warning("redis.fallback_fakeredis", extra={"event_data": {}})
            return _backend
        except ImportError:
            pass

        # 3) Memoria propia
        _backend = RedisBackend(client=MemoryRedis(), kind="memory")
        logger.warning("redis.fallback_memory", extra={"event_data": {}})
        return _backend


async def ping_redis() -> Dict[str, Any]:
    """Estado de conexión para el endpoint /health."""
    backend = await get_redis()
    ok = await backend.ping()
    return {"connected": ok, "backend": backend.kind}