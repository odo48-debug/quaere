"""Servicio de Metering: registra cada llamada exitosa por API key.

Diseñado para enchufar facturación (Stripe Metered Billing o base de datos)
sin tocar los routers: los routers solo llaman a `MeteringService.record(...)`.
"""

from __future__ import annotations

import json
import secrets
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .config import Settings
from .logging import get_logger
from .redis_client import RedisBackend

logger = get_logger("privacy_proxy.metering")


@dataclass
class UsageEvent:
    api_key_id: str
    endpoint: str
    pages_processed: int = 0
    characters_processed: int = 0
    entities_redacted: int = 0
    processing_time_ms: float = 0.0
    session_id: str = ""
    language: str = "es"
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class AuditReceipt:
    """Recibo de auditoría verificable sin PII (cumplimiento RGPD / ENS)."""

    audit_id: str
    timestamp: str
    endpoint: str
    document_sha256: str
    source_type: str  # "pdf" | "image"
    template: str
    pages_processed: int
    ocr_pages: int
    ocr_engine: str
    entities_total: int
    entities_by_type: Dict[str, int]
    llm_provider: str
    llm_model: str
    zero_pii_sent: bool
    tokens_rehydrated: int
    vault_session_id: str
    vault_cipher: str
    vault_status: str  # "burned" | "active"
    burned_at: Optional[str]
    timings_ms: Dict[str, float]


def new_audit_id() -> str:
    return f"aud_{secrets.token_urlsafe(12)}"


class MeteringBackend(ABC):
    @abstractmethod
    async def record(self, event: UsageEvent) -> None:
        ...


class LogMeteringBackend(MeteringBackend):
    """Logs estructurados en JSON: el camino más simple y observable.

    TODO(billing): implementar `StripeMeteringBackend` que emita eventos de
    meter con `settings.stripe_meter_event_name` (p. ej. `privacy_proxy_requests`)
    usando `stripe.billing.MeterEventService` y el identificador de cliente.
    """

    async def record(self, event: UsageEvent) -> None:
        logger.info(
            "metering.event",
            extra={"event_data": {"event": asdict(event)}},
        )


class MeteringService:
    def __init__(self, settings: Settings, redis: RedisBackend) -> None:
        self.settings = settings
        self.redis = redis
        self.backend: MeteringBackend = LogMeteringBackend()

    async def record(
        self,
        *,
        api_key_id: str,
        endpoint: str,
        pages_processed: int = 0,
        characters_processed: int = 0,
        entities_redacted: int = 0,
        processing_time_ms: float = 0.0,
        session_id: str = "",
        language: str = "es",
        entity_counts: Optional[Dict[str, int]] = None,
    ) -> UsageEvent:
        event = UsageEvent(
            api_key_id=api_key_id,
            endpoint=endpoint,
            pages_processed=pages_processed,
            characters_processed=characters_processed,
            entities_redacted=entities_redacted,
            processing_time_ms=round(processing_time_ms, 3),
            session_id=session_id,
            language=language,
        )
        await self.backend.record(event)
        await self._bump_counters(event, entity_counts=entity_counts)
        return event

    async def _bump_counters(
        self,
        event: UsageEvent,
        *,
        entity_counts: Optional[Dict[str, int]] = None,
    ) -> None:
        """Acumuladores por API key (hashes en Redis) para el endpoint /v1/usage/me."""
        try:
            client = self.redis.client
            ttl_seconds = self.settings.usage_retention_days * 86400
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

            key = f"pp:usage:{event.api_key_id}"
            daily_key = f"pp:usage:{event.api_key_id}:daily:{today}"
            types_key = f"pp:usage:{event.api_key_id}:types"

            is_redaction = event.endpoint.startswith("/v1/redact")
            is_rehydration = event.endpoint == "/v1/rehydrate"

            pipe = client.pipeline()
            pipe.hincrby(key, "calls", 1)
            if is_redaction:
                pipe.hincrby(key, "redactions", 1)
            if is_rehydration:
                pipe.hincrby(key, "rehydrations", 1)
            pipe.hincrby(key, "characters_processed", event.characters_processed)
            pipe.hincrby(key, "pages_processed", event.pages_processed)
            pipe.hincrby(key, "entities_redacted", event.entities_redacted)
            pipe.hincrby(key, "processing_time_ms", int(event.processing_time_ms))
            pipe.expire(key, ttl_seconds)

            pipe.hincrby(daily_key, "calls", 1)
            if is_redaction:
                pipe.hincrby(daily_key, "redactions", 1)
            if is_rehydration:
                pipe.hincrby(daily_key, "rehydrations", 1)
            pipe.hincrby(daily_key, "characters_processed", event.characters_processed)
            pipe.hincrby(daily_key, "pages_processed", event.pages_processed)
            pipe.hincrby(daily_key, "entities_redacted", event.entities_redacted)
            pipe.expire(daily_key, ttl_seconds)

            if entity_counts:
                for entity_type, count in entity_counts.items():
                    if count > 0:
                        pipe.hincrby(types_key, entity_type, int(count))
                pipe.expire(types_key, ttl_seconds)

            await pipe.execute()
        except Exception as exc:  # el metering nunca debe tumbar la petición
            logger.warning(
                "metering.counters_failed",
                extra={"event_data": {"reason": str(exc)}},
            )

    async def usage_for(self, api_key_id: str) -> Dict[str, int]:
        try:
            raw = await self.redis.client.hgetall(f"pp:usage:{api_key_id}")
            return {k: int(v) for k, v in (raw or {}).items()}
        except Exception:
            return {}

    async def daily_usage_for(
        self, api_key_id: str, days: int = 14
    ) -> List[Dict[str, Any]]:
        """Devuelve métricas diarias reales (solo los días con actividad registrada)."""
        out: List[Dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        for offset in range(days - 1, -1, -1):
            day = (now - timedelta(days=offset)).strftime("%Y-%m-%d")
            try:
                raw = await self.redis.client.hgetall(
                    f"pp:usage:{api_key_id}:daily:{day}"
                )
            except Exception:
                raw = {}
            if not raw:
                continue
            out.append(
                {
                    "date": day,
                    "calls": int(raw.get("calls", 0)),
                    "redactions": int(raw.get("redactions", 0)),
                    "rehydrations": int(raw.get("rehydrations", 0)),
                    "entities": int(raw.get("entities_redacted", 0)),
                    "characters": int(raw.get("characters_processed", 0)),
                    "pages": int(raw.get("pages_processed", 0)),
                }
            )
        return out

    async def entity_breakdown_for(self, api_key_id: str) -> Dict[str, int]:
        try:
            raw = await self.redis.client.hgetall(f"pp:usage:{api_key_id}:types")
            return {k: int(v) for k, v in (raw or {}).items() if int(v) > 0}
        except Exception:
            return {}

    async def register_session(
        self,
        api_key_id: str,
        session_id: str,
        *,
        tokens: int,
        endpoint: str,
        ttl_seconds: int,
    ) -> None:
        """Guarda metadatos de sesión (sin PII) para listar sesiones activas."""
        try:
            now_ms_val = int(time.time() * 1000)
            payload = json.dumps(
                {
                    "id": session_id,
                    "tokens": tokens,
                    "endpoint": endpoint,
                    "createdAt": now_ms_val,
                    "expiresAt": now_ms_val + ttl_seconds * 1000,
                }
            )
            sessions_key = f"pp:sessions:{api_key_id}"
            await self.redis.client.hset(sessions_key, session_id, payload)
            await self.redis.client.expire(sessions_key, max(ttl_seconds * 2, 3600))
        except Exception as exc:
            logger.warning(
                "metering.register_session_failed",
                extra={"event_data": {"reason": str(exc)}},
            )

    async def unregister_session(self, api_key_id: str, session_id: str) -> None:
        try:
            await self.redis.client.hdel(f"pp:sessions:{api_key_id}", session_id)
        except Exception:
            pass

    async def has_session(self, api_key_id: str, session_id: str) -> bool:
        try:
            raw = await self.redis.client.hgetall(f"pp:sessions:{api_key_id}")
            return session_id in (raw or {})
        except Exception:
            return False

    async def active_sessions_for(
        self, api_key_id: str, vault: Any
    ) -> List[Dict[str, Any]]:
        """Lista sesiones activas reales comprobando el TTL en el vault."""
        sessions_key = f"pp:sessions:{api_key_id}"
        try:
            raw = await self.redis.client.hgetall(sessions_key)
        except Exception:
            return []
        if not raw:
            return []

        now_ms_val = int(time.time() * 1000)
        stale: List[str] = []
        active: List[Dict[str, Any]] = []
        for sid, serialized in raw.items():
            try:
                meta = json.loads(serialized)
            except Exception:
                stale.append(sid)
                continue
            ttl = await vault.ttl(sid)
            if ttl <= 0:
                stale.append(sid)
                continue
            active.append(
                {
                    "id": sid,
                    "tokens": int(meta.get("tokens", 0)),
                    "endpoint": meta.get("endpoint", ""),
                    "createdAt": int(meta.get("createdAt", now_ms_val)),
                    "expiresAt": now_ms_val + ttl * 1000,
                }
            )
        if stale:
            try:
                await self.redis.client.hdel(sessions_key, *stale)
            except Exception:
                pass
        active.sort(key=lambda item: item["createdAt"], reverse=True)
        return active

    async def record_audit(
        self,
        api_key_id: str,
        receipt: AuditReceipt,
        *,
        max_entries: int = 100,
    ) -> None:
        """Registra un recibo de auditoría sin PII en logs JSON y cola Redis."""
        payload_dict = asdict(receipt)
        logger.info("audit.receipt", extra={"event_data": {"audit": payload_dict}})
        try:
            audit_key = f"pp:audit:{api_key_id}"
            ttl_seconds = self.settings.usage_retention_days * 86400
            pipe = self.redis.client.pipeline()
            pipe.lpush(audit_key, json.dumps(payload_dict, ensure_ascii=False))
            pipe.ltrim(audit_key, 0, max_entries - 1)
            pipe.expire(audit_key, ttl_seconds)
            await pipe.execute()
        except Exception as exc:
            logger.warning(
                "metering.audit_store_failed",
                extra={"event_data": {"reason": str(exc)}},
            )

    async def list_audits(
        self,
        api_key_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Devuelve los recibos de auditoría más recientes de la API key."""
        try:
            raw_list = await self.redis.client.lrange(
                f"pp:audit:{api_key_id}", 0, max(0, limit - 1)
            )
        except Exception:
            return []
        out: List[Dict[str, Any]] = []
        for item in raw_list or []:
            try:
                out.append(json.loads(item))
            except Exception:
                continue
        return out


def now_ms() -> float:
    return time.perf_counter() * 1000