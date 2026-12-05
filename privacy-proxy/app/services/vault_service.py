"""Vault Service: almacenamiento efímero y cifrado del mapa de desencriptación.

Cada petición de redacción genera un `session_id`. El diccionario inverso
`{token: valor_original}` se cifra con AES-256-GCM y se guarda en Redis con
TTL configurable (900 s por defecto → Zero-Data Retention).
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from ..core.logging import get_logger
from ..core.redis_client import RedisBackend
from ..core.security import VaultCipher

logger = get_logger(__name__)


class VaultService:
    def __init__(
        self,
        redis: RedisBackend,
        cipher: VaultCipher,
        ttl_seconds: int = 900,
        key_prefix: str = "pp:vault",
    ) -> None:
        self.redis = redis
        self.cipher = cipher
        self.ttl_seconds = ttl_seconds
        self.key_prefix = key_prefix

    def _key(self, session_id: str) -> str:
        return f"{self.key_prefix}:{session_id}"

    async def store(
        self,
        session_id: str,
        mapping: Dict[str, str],
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Cifra y guarda el mapa token -> original con TTL."""
        payload = json.dumps(
            {"map": mapping, "meta": meta or {}}, ensure_ascii=False
        )
        encrypted = self.cipher.encrypt(payload)
        await self.redis.client.setex(self._key(session_id), self.ttl_seconds, encrypted)
        logger.info(
            "vault.stored",
            extra={
                "event_data": {
                    "session_id": session_id,
                    "tokens": len(mapping),
                    "ttl_seconds": self.ttl_seconds,
                    "backend": self.redis.kind,
                }
            },
        )

    async def load(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Descifra el mapa de una sesión. None si no existe/caducó/tampered."""
        raw = await self.redis.client.get(self._key(session_id))
        if not raw:
            return None
        try:
            data = json.loads(self.cipher.decrypt(raw))
        except Exception as exc:
            logger.warning(
                "vault.decrypt_failed",
                extra={"event_data": {"session_id": session_id, "reason": str(exc)}},
            )
            return None
        return data

    async def burn(self, session_id: str) -> bool:
        """Destruye la clave inmediatamente (burn_after_reading)."""
        deleted = await self.redis.client.delete(self._key(session_id))
        return bool(deleted)

    async def ttl(self, session_id: str) -> int:
        """Segundos restantes (-2 no existe, -1 sin caducidad)."""
        try:
            return int(await self.redis.client.ttl(self._key(session_id)))
        except Exception:
            return -2