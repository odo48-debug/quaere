"""Quaere — punto de entrada FastAPI.

Middleware:
- Tiempos de proceso en cabecera X-Process-Time-Ms.
- Conteo de llamadas por API key (fire-and-forget sobre Redis).
- Logs de acceso estructurados.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any, AsyncIterator, Dict

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.deps import (
    get_ocr_service,
    get_presidio_service,
    get_vault_service,
    set_presidio_service,
)
from .api.v1 import router as v1_router
from .core.config import Settings, get_settings
from .core.logging import configure_logging, get_logger
from .core.redis_client import RedisBackend, get_redis, ping_redis
from .core.security import VaultCipher, api_key_fingerprint

logger = get_logger("privacy_proxy")

DEV_DEFAULT_KEYS = {"pp-dev-key-0001", "pp-dev-key-0002"}


def validate_production_startup(settings: Settings, redis_backend: RedisBackend) -> None:
    """Valida requisitos críticos de seguridad antes de aceptar tráfico en producción."""
    if settings.environment != "prod":
        return

    VaultCipher.from_settings(settings)

    if not settings.api_key_list:
        raise RuntimeError("PP_API_KEYS debe definir al menos una API key en producción.")

    if not settings.allow_dev_keys_in_prod and any(
        k in DEV_DEFAULT_KEYS for k in settings.api_key_list
    ):
        raise RuntimeError(
            "No se permiten las claves de desarrollo pp-dev-key-* en producción."
        )

    if settings.require_real_redis and redis_backend.kind != "redis":
        raise RuntimeError(
            f"Producción requiere Redis real (backend actual: {redis_backend.kind}). "
            "Configura PP_REDIS_URL."
        )


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "app.starting",
        extra={
            "event_data": {
                "environment": settings.environment,
                "version": settings.api_version,
            }
        },
    )
    # Precalienta el motor NLP en un hilo (cargar spaCy tarda segundos).
    try:
        service = await asyncio.to_thread(get_presidio_service)
        logger.info(
            "app.nlp_ready",
            extra={"event_data": {"engine": service.engine_kind, "models": service.loaded_models}},
        )
    except Exception as exc:  # el servicio sigue arriba en modo degradado
        logger.error("app.nlp_warmup_failed", extra={"event_data": {"reason": str(exc)}})
    if settings.environment == "prod":
        redis_backend = await get_redis()
        validate_production_startup(settings, redis_backend)
        await get_vault_service()
    else:
        try:
            await get_vault_service()
            await get_redis()
        except Exception as exc:
            logger.warning("app.vault_warmup_failed", extra={"event_data": {"reason": str(exc)}})
    yield
    logger.info("app.stopping", extra={"event_data": {}})


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=settings.app_description,
        version=settings.api_version,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.include_router(v1_router)

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["*"],
            allow_credentials=False,
        )

    @app.middleware("http")
    async def observability_middleware(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/v1"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
            response.headers["Pragma"] = "no-cache"

        api_key = request.headers.get("x-api-key")
        if api_key and request.url.path.startswith("/v1"):
            # Conteo de llamadas por API key sin bloquear la respuesta.
            key_id = api_key_fingerprint(api_key)
            task = asyncio.create_task(_bump_request_counter(key_id))
            task.add_done_callback(lambda t: t.exception())

        logger.info(
            "http.access",
            extra={
                "event_data": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "elapsed_ms": round(elapsed_ms, 2),
                }
            },
        )
        return response

    @app.get("/", tags=["ops"], summary="Info del servicio")
    async def root() -> Dict[str, Any]:
        return {
            "service": settings.app_name,
            "version": settings.api_version,
            "docs": "/docs",
            "health": "/health",
                "endpoints": [
                    "POST /v1/redact",
                    "POST /v1/extract",
                    "GET /v1/audit",
                    "POST /v1/redact/pdf",
                    "POST /v1/redact/image",
                    "POST /v1/redact/text",
                    "POST /v1/rehydrate",
                    "POST /v1/rehydrate/json",
                    "GET /v1/usage/me",
                    "DELETE /v1/sessions/{session_id}",
                    "GET /health",
                ],
        }

    @app.get("/health", tags=["ops"], summary="Estado del servicio")
    async def health() -> JSONResponse:
        redis_info = await ping_redis()
        service = get_presidio_service()
        ocr = get_ocr_service()
        healthy = redis_info["connected"]
        return JSONResponse(
            status_code=200 if healthy else 503,
            content={
                "status": "ok" if healthy else "degraded",
                "service": settings.app_name,
                "version": settings.api_version,
                "environment": settings.environment,
                "nlp": {
                    "engine": service.engine_kind,
                    "models_loaded": service.loaded_models,
                    "fallback_reason": service.fallback_reason,
                    "supported_languages": settings.supported_language_list,
                    "default_entities": [
                        "PERSON",
                        "LOCATION",
                        "EMAIL",
                        "PHONE_NUMBER",
                        "US_PHONE",
                        "CREDIT_CARD",
                        "ES_DNI",
                        "ES_NIE",
                        "ES_CIF",
                        "EU_IBAN",
                        "ES_CCC",
                        "US_SSN",
                        "US_ITIN",
                        "US_EIN",
                        "US_ABA_ROUTING",
                    ],
                },
                "redis": redis_info,
                "vault": {
                    "cipher": "AES-256-GCM",
                    "ttl_seconds": settings.vault_ttl_seconds,
                    "retention": "zero-data-retention",
                },
                "llm": {
                    "mode": "byok",
                    "supported_providers": [
                        "anthropic",
                        "openai",
                        "gemini",
                        "groq",
                        "mistral",
                        "openrouter",
                        "custom",
                    ],
                    "configured": bool(
                        settings.llm_base_url.strip() and settings.llm_model.strip()
                    ),
                    "model": settings.llm_model.strip() or None,
                },
                "ocr": {
                    "engine": ocr.engine_kind,
                },
            },
        )

    return app


async def _bump_request_counter(key_id: str) -> None:
    try:
        redis = await get_redis()
        bucket = f"pp:middleware:{key_id}:requests"
        await redis.client.incr(bucket)
        await redis.client.expire(bucket, 86400)
    except Exception:
        pass  # métricas best-effort


app = create_app()