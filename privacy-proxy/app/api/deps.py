"""Dependencias de FastAPI: auth por X-API-Key, rate limit y providers."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request, status

from ..core.config import Settings, get_settings
from ..core.metering import MeteringService
from ..core.redis_client import RedisBackend, get_redis
from ..core.security import VaultCipher, api_key_fingerprint
from ..services.llm_service import LLMService
from ..services.ocr_service import OCRService
from ..services.presidio_service import PresidioService
from ..services.vault_service import VaultService

# ---------------------------------------------------------------------------
# Principiante autenticado
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ApiKeyPrincipal:
    key_id: str  # huella SHA-256 (no reversible) de la API key
    raw_key: str


async def require_api_key(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> ApiKeyPrincipal:
    """Valida la cabecera X-API-Key contra las claves configuradas."""
    settings = get_settings()
    if not x_api_key or x_api_key not in settings.api_key_list:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta la cabecera X-API-Key o la clave no es válida.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return ApiKeyPrincipal(key_id=api_key_fingerprint(x_api_key), raw_key=x_api_key)


# ---------------------------------------------------------------------------
# Rate limit por API key (ventana deslizante por minuto, best-effort)
# ---------------------------------------------------------------------------


async def enforce_rate_limit(
    principal: ApiKeyPrincipal = Depends(require_api_key),
) -> ApiKeyPrincipal:
    settings = get_settings()
    bucket = f"pp:rl:{principal.key_id}:{int(time.time() // 60)}"
    try:
        redis: RedisBackend = await get_redis()
        hits = int(await redis.client.incr(bucket))
        if hits == 1:
            await redis.client.expire(bucket, 120)
        if hits > settings.rate_limit_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Límite de {settings.rate_limit_per_minute} peticiones/minuto "
                    "por API key alcanzado."
                ),
                headers={"Retry-After": "60"},
            )
    except HTTPException:
        raise
    except Exception:
        pass  # fail-open: Redis caído no debe bloquear el servicio
    return principal


# ---------------------------------------------------------------------------
# Providers de servicios (singletons por proceso)
# ---------------------------------------------------------------------------

_presidio_service: Optional[PresidioService] = None
_vault_service: Optional[VaultService] = None
_metering_service: Optional[MeteringService] = None
_llm_service: Optional[LLMService] = None
_ocr_service: Optional[OCRService] = None


def set_presidio_service(service: Optional[PresidioService]) -> None:
    """Permite inyectar un servicio alternativo (tests)."""
    global _presidio_service
    _presidio_service = service


def get_presidio_service() -> PresidioService:
    global _presidio_service
    if _presidio_service is None:
        _presidio_service = PresidioService.build(get_settings())
    return _presidio_service


def set_vault_service(service: Optional[VaultService]) -> None:
    global _vault_service
    _vault_service = service


async def get_vault_service() -> VaultService:
    global _vault_service
    if _vault_service is None:
        settings = get_settings()
        redis = await get_redis()
        cipher = VaultCipher.from_settings(settings)
        _vault_service = VaultService(
            redis=redis,
            cipher=cipher,
            ttl_seconds=settings.vault_ttl_seconds,
            key_prefix=settings.vault_key_prefix,
        )
    return _vault_service


def reset_vault_service() -> None:
    global _vault_service
    _vault_service = None


async def get_metering_service() -> MeteringService:
    global _metering_service
    if _metering_service is None:
        _metering_service = MeteringService(get_settings(), await get_redis())
    return _metering_service


def reset_metering_service() -> None:
    global _metering_service
    _metering_service = None


def set_llm_service(service: Optional[LLMService]) -> None:
    """Permite inyectar un cliente LLM alternativo (tests)."""
    global _llm_service
    _llm_service = service


def get_llm_service() -> LLMService:
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService(get_settings())
    return _llm_service


def set_ocr_service(service: Optional[OCRService]) -> None:
    """Permite inyectar un motor OCR alternativo (tests)."""
    global _ocr_service
    _ocr_service = service


def get_ocr_service() -> OCRService:
    global _ocr_service
    if _ocr_service is None:
        _ocr_service = OCRService.build()
    return _ocr_service