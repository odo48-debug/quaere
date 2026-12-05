"""Router /v1: redact/text, redact/pdf, rehydrate y usage."""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field, field_validator

from ..core.config import get_settings
from ..core.logging import get_logger
from ..core.metering import AuditReceipt, MeteringService, new_audit_id
from ..core.security import new_session_id
from ..services.llm_service import (
    KNOWN_LLM_PROVIDERS,
    LLMConfigError,
    LLMService,
    LLMUpstreamError,
    PRIVACY_EXTRACT_SYSTEM_PROMPT,
    PRIVACY_EXTRACT_SYSTEM_PROMPT_EN,
)
from ..services.ocr_service import (
    SUPPORTED_IMAGE_CONTENT_TYPES,
    OCRError,
    OCRService,
)
from ..services.pdf_service import PDFError, PDFService
from ..services.presidio_service import (
    DEFAULT_ENTITIES,
    PresidioService,
    TOKEN_RE,
)
from ..services.vault_service import VaultService
from .deps import (
    ApiKeyPrincipal,
    enforce_rate_limit,
    get_llm_service,
    get_metering_service,
    get_ocr_service,
    get_presidio_service,
    get_vault_service,
    require_api_key,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/v1", tags=["quaere"])


# ---------------------------------------------------------------------------
# Schemas (Pydantic v2 estricto)
# ---------------------------------------------------------------------------


class UsageOut(BaseModel):
    characters_processed: int
    entities_redacted: int
    pages_processed: int = 0
    processing_time_ms: float


class RedactTextRequest(BaseModel):
    text: str = Field(..., description="Texto con posible PII a anonimizar.")
    language: str = Field("es", description="Idioma del texto: es | en")
    entities: Optional[List[str]] = Field(
        default=None,
        description=(
            "Subconjunto de entidades a redactar. Por defecto: "
            + ", ".join(DEFAULT_ENTITIES)
        ),
    )

    @field_validator("language")
    @classmethod
    def _check_language(cls, value: str) -> str:
        settings = get_settings()
        if value not in settings.supported_language_list:
            raise ValueError(
                f"Idioma no soportado: {value!r}. "
                f"Supporteds: {settings.supported_language_list}"
            )
        return value

    @field_validator("text")
    @classmethod
    def _check_text(cls, value: str) -> str:
        settings = get_settings()
        if not value.strip():
            raise ValueError("El texto no puede estar vacío.")
        if len(value) > settings.max_text_chars:
            raise ValueError(
                f"Texto demasiado largo ({len(value)} chars). "
                f"Máximo: {settings.max_text_chars}."
            )
        return value


class RedactTextResponse(BaseModel):
    session_id: str
    redacted_text: str
    entities_found: Dict[str, Any]
    usage: UsageOut


class PdfPageMetrics(BaseModel):
    page: int
    characters: int
    entities: int


class RedactPdfResponse(BaseModel):
    session_id: str
    redacted_text: str
    pages: List[PdfPageMetrics]
    entities_found: Dict[str, Any]
    usage: UsageOut


class RehydrateRequest(BaseModel):
    session_id: str = Field(..., pattern=r"^sess_[A-Za-z0-9_\-]{6,64}$")
    text: str = Field(..., description="Respuesta del LLM con tokens [TIPO_n].")
    burn_after_reading: bool = Field(
        default=True,
        description="Destruye la clave del vault inmediatamente tras desencriptar.",
    )

    @field_validator("text")
    @classmethod
    def _check_text(cls, value: str) -> str:
        settings = get_settings()
        if not value:
            raise ValueError("El texto no puede estar vacío.")
        if len(value) > settings.max_text_chars * 2:
            raise ValueError("Texto demasiado largo.")
        return value


class RehydrateResponse(BaseModel):
    session_id: str
    text: str
    tokens_replaced: int
    session_status: str  # "burned" | "active"
    usage: UsageOut


class RehydrateJsonRequest(BaseModel):
    data: Any = Field(
        ...,
        description="Objeto o array JSON devuelto por el LLM con tokens [TIPO_n].",
    )
    mapping: Optional[Dict[str, str]] = Field(
        default=None,
        description="Tabla de equivalencias devuelta por POST /v1/redact (modo stateless).",
    )
    session_id: Optional[str] = Field(
        default=None,
        pattern=r"^sess_[A-Za-z0-9_\-]{6,64}$",
        description="ID de sesión del vault (alternativa a mapping).",
    )
    burn_after_reading: bool = Field(
        default=True,
        description="Si se usa session_id, destruye la clave del vault tras rehidratar.",
    )


class RehydrateJsonResponse(BaseModel):
    data: Any
    tokens_replaced: int
    session_status: str  # "stateless" | "burned" | "active"
    usage: UsageOut


class RedactImageResponse(BaseModel):
    session_id: str
    redacted_text: str
    ocr_engine: str
    entities_found: Dict[str, Any]
    usage: UsageOut


class RedactDocumentResponse(BaseModel):
    redacted_text: str
    mapping: Dict[str, str]
    source_type: str  # "pdf" | "image"
    ocr_engine: str
    ocr_pages: int
    pages: List[PdfPageMetrics]
    entities_found: Dict[str, Any]
    audit_id: str
    document_sha256: str
    usage: UsageOut


class AuditReceiptOut(BaseModel):
    audit_id: str
    timestamp: str
    endpoint: str
    document_sha256: str
    source_type: str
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
    vault_status: str
    burned_at: Optional[str] = None
    timings_ms: Dict[str, float]


class ExtractResponse(BaseModel):
    session_id: str
    session_status: str  # "burned" | "active"
    source_type: str  # "pdf" | "image"
    template: str
    ocr_engine: str
    ocr_pages: int
    output_format: str  # "json" | "markdown"
    extracted_text: str
    extracted_data: Optional[Any] = None
    redacted_document: str
    redacted_output: str
    pages: List[PdfPageMetrics]
    entities_found: Dict[str, Any]
    tokens_replaced: int
    provider: str
    model: str
    usage: UsageOut
    audit: AuditReceiptOut


DOCUMENT_TEMPLATES: Dict[str, str] = {
    "auto": (
        "Detecta el tipo de documento y extrae sus datos estructurados clave "
        "(tipo_documento, titulares_o_partes, documentos_identidad, iban_o_cuentas, "
        "importes, fechas, direcciones y resumen_objeto)."
    ),
    "nota_simple": (
        "Extrae los datos registrales de esta Nota Simple: municipio_registro, "
        "numero_finca, cru_idufir, descripcion_inmueble, ubicacion, titulares "
        "(lista con nombre, nif, porcentaje y titulo_adquisicion), notario, "
        "cargas_vigentes y fecha_emision."
    ),
    "factura": (
        "Extrae los datos fiscales de esta factura o recibo: emisor_nombre, "
        "emisor_cif_nif, cliente_nombre, cliente_nif, numero_factura, fecha_emision, "
        "fecha_vencimiento, conceptos_principales, base_imponible, tipo_iva, "
        "cuota_iva, retencion_irpf, importe_total e iban_pago."
    ),
    "contrato": (
        "Extrae los elementos esenciales del contrato o escritura: tipo_contrato, "
        "lugar_y_fecha, partes_firmantes (rol, nombre, dni_cif, domicilio), "
        "objeto_contrato, importe_o_contraprestacion, duracion_vigencia, "
        "iban_domiciliacion y obligaciones_clave."
    ),
    "nomina": (
        "Extrae los datos laborales de la nómina: empresa_nombre, empresa_cif, "
        "trabajador_nombre, trabajador_dni_nie, categoria_profesional, periodo_liquidacion, "
        "total_devengado_bruto, deducciones_seguridad_social, retencion_irpf, "
        "liquido_a_percibir e iban_abono."
    ),
    "identidad": (
        "Extrae los datos del documento de identidad (DNI/NIE/Pasaporte): "
        "tipo_documento, numero_documento, nombre, apellidos, nacionalidad, "
        "fecha_nacimiento, fecha_validez y domicilio."
    ),
    "w9": (
        "Extract structured IRS Form W-9 fields: taxpayer_name, business_name, "
        "federal_tax_classification, llc_tax_class, address, taxpayer_tin_ssn_or_ein, "
        "certification_date, and contact_info."
    ),
    "us_invoice": (
        "Extract structured US vendor invoice / ACH remittance fields: vendor_name, "
        "vendor_ein, customer_name, customer_contact, invoice_number, issue_date, "
        "due_date, line_items, subtotal, sales_tax, total_amount_usd, bank_name, "
        "aba_routing_number, and ach_account_reference."
    ),
    "w2_1099": (
        "Extract structured IRS Form W-2 / 1099 fields: tax_year, form_type, "
        "employer_or_payer_name, employer_ein, employee_or_recipient_name, "
        "recipient_ssn_or_tin, recipient_address, wages_or_nonemployee_compensation, "
        "federal_income_tax_withheld, social_security_wages, medicare_wages, and state_tax_withheld."
    ),
}

DOCUMENT_AUTO_PROMPT_EN = (
    "Detect the document type and extract its key structured fields "
    "(document_type, parties_or_holders, tax_or_id_numbers, bank_or_routing_numbers, "
    "amounts, dates, addresses, and summary)."
)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------


def _entity_counts(entities_found: Dict[str, Any]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for info in entities_found.values():
        etype = info.get("entity_type")
        if etype:
            counts[etype] = counts.get(etype, 0) + 1
    return counts


def _parse_entities_form(raw: Optional[str]) -> Optional[List[str]]:
    if raw is None or not raw.strip():
        return None
    stripped = raw.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El campo 'entities' debe ser un JSON array o lista separada por comas.",
            ) from exc
        if not isinstance(parsed, list) or any(not isinstance(x, str) for x in parsed):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El campo 'entities' debe contener cadenas de texto.",
            )
        return [x.strip() for x in parsed if x.strip()] or None
    return [x.strip() for x in stripped.split(",") if x.strip()] or None


_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".tiff", ".tif", ".bmp")
_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/octet-stream",
    "binary/octet-stream",
}


def _detect_source_type(file: UploadFile) -> str:
    content_type = (file.content_type or "").lower()
    filename = (file.filename or "").lower()
    if content_type in SUPPORTED_IMAGE_CONTENT_TYPES or filename.endswith(_IMAGE_EXTENSIONS):
        return "image"
    if content_type in _PDF_CONTENT_TYPES or filename.endswith(".pdf") or not content_type:
        return "pdf"
    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail=(
            f"Content-Type no soportado: {content_type}. "
            "Se espera PDF (application/pdf) o imagen (PNG, JPEG, WEBP, TIFF, BMP)."
        ),
    )


async def _read_validated_bytes(file: UploadFile, language: str) -> bytes:
    settings = get_settings()
    if language not in settings.supported_language_list:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Idioma no soportado: {language!r}",
        )
    data = await file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo está vacío."
        )
    if len(data) > settings.max_pdf_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Archivo demasiado grande. Máximo: {settings.max_pdf_mb} MB.",
        )
    return data


async def _extract_validated_pdf(
    file: UploadFile,
    language: str,
    ocr: Optional[OCRService] = None,
) -> tuple[List[str], int, bytes]:
    content_type = (file.content_type or "").lower()
    if content_type and content_type not in _PDF_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Content-Type no soportado: {content_type}. Se espera application/pdf.",
        )
    data = await _read_validated_bytes(file, language)
    try:
        pages, ocr_pages = PDFService.extract_pages_hybrid(data, ocr_service=ocr)
        return pages, ocr_pages, data
    except (PDFError, OCRError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


def _parse_json_output(raw: str) -> Optional[Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------------------
# POST /v1/redact/text
# ---------------------------------------------------------------------------


@router.post(
    "/redact/text",
    response_model=RedactTextResponse,
    summary="Anonimiza texto con tokens reversibles",
    dependencies=[Depends(enforce_rate_limit)],
)
async def redact_text(
    body: RedactTextRequest,
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    vault: VaultService = Depends(get_vault_service),
    metering: MeteringService = Depends(get_metering_service),
) -> RedactTextResponse:
    started = time.perf_counter()

    result = service.redact(body.text, language=body.language, entities=body.entities)
    session_id = new_session_id()
    await vault.store(
        session_id,
        result.mapping,
        meta={
            "endpoint": "/v1/redact/text",
            "api_key_id": principal.key_id,
            "language": body.language,
            "engine": result.engine,
        },
    )

    elapsed_ms = (time.perf_counter() - started) * 1000
    await metering.register_session(
        principal.key_id,
        session_id,
        tokens=result.tokens_used,
        endpoint="/v1/redact/text",
        ttl_seconds=vault.ttl_seconds,
    )
    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/redact/text",
        characters_processed=len(body.text),
        entities_redacted=result.tokens_used,
        processing_time_ms=elapsed_ms,
        session_id=session_id,
        language=body.language,
        entity_counts=_entity_counts(result.entities_found),
    )

    return RedactTextResponse(
        session_id=session_id,
        redacted_text=result.redacted_text,
        entities_found=result.entities_found,
        usage=UsageOut(
            characters_processed=len(body.text),
            entities_redacted=result.tokens_used,
            pages_processed=0,
            processing_time_ms=round(elapsed_ms, 3),
        ),
    )


# ---------------------------------------------------------------------------
# POST /v1/redact/pdf
# ---------------------------------------------------------------------------


@router.post(
    "/redact/pdf",
    response_model=RedactPdfResponse,
    summary="Extrae texto de un PDF y lo anonimiza con coherencia entre páginas",
    dependencies=[Depends(enforce_rate_limit)],
)
async def redact_pdf(
    file: UploadFile = File(..., description="PDF a procesar (multipart/form-data)"),
    language: str = Form("es"),
    entities: Optional[str] = Form(default=None),
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    vault: VaultService = Depends(get_vault_service),
    metering: MeteringService = Depends(get_metering_service),
    ocr: OCRService = Depends(get_ocr_service),
) -> RedactPdfResponse:
    started = time.perf_counter()
    pages, _ocr_pages, _raw_bytes = await _extract_validated_pdf(file, language, ocr=ocr)
    parsed_entities = _parse_entities_form(entities)

    # Texto combinado: una sola pasada => tokens coherentes entre páginas.
    combined = "\n\n".join(pages)
    result = service.redact(combined, language=language, entities=parsed_entities)

    session_id = new_session_id()
    await vault.store(
        session_id,
        result.mapping,
        meta={
            "endpoint": "/v1/redact/pdf",
            "api_key_id": principal.key_id,
            "language": language,
            "engine": result.engine,
            "filename": file.filename,
        },
    )

    # Métricas de auditoría por página (conteo de tokens en cada página).
    page_metrics: List[PdfPageMetrics] = []
    for index, page_text in enumerate(result.redacted_text.split("\n\n"), start=1):
        page_metrics.append(
            PdfPageMetrics(
                page=index,
                characters=len(pages[index - 1]) if index <= len(pages) else len(page_text),
                entities=len(TOKEN_RE.findall(page_text)),
            )
        )

    elapsed_ms = (time.perf_counter() - started) * 1000
    await metering.register_session(
        principal.key_id,
        session_id,
        tokens=result.tokens_used,
        endpoint="/v1/redact/pdf",
        ttl_seconds=vault.ttl_seconds,
    )
    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/redact/pdf",
        pages_processed=len(pages),
        characters_processed=len(combined),
        entities_redacted=result.tokens_used,
        processing_time_ms=elapsed_ms,
        session_id=session_id,
        language=language,
        entity_counts=_entity_counts(result.entities_found),
    )

    return RedactPdfResponse(
        session_id=session_id,
        redacted_text=result.redacted_text,
        pages=page_metrics,
        entities_found=result.entities_found,
        usage=UsageOut(
            characters_processed=len(combined),
            entities_redacted=result.tokens_used,
            pages_processed=len(pages),
            processing_time_ms=round(elapsed_ms, 3),
        ),
    )


# ---------------------------------------------------------------------------
# POST /v1/rehydrate
# ---------------------------------------------------------------------------


@router.post(
    "/rehydrate",
    response_model=RehydrateResponse,
    summary="Desencripta tokens de una respuesta del LLM",
    dependencies=[Depends(enforce_rate_limit)],
)
async def rehydrate(
    body: RehydrateRequest,
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    vault: VaultService = Depends(get_vault_service),
    metering: MeteringService = Depends(get_metering_service),
) -> RehydrateResponse:
    started = time.perf_counter()

    session = await vault.load(body.session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Sesión no encontrada o caducada (TTL del vault). "
                "Vuelve a redactar el texto original."
            ),
        )

    mapping: Dict[str, str] = session.get("map", {})
    text, replaced = service.rehydrate(body.text, mapping)

    session_status = "active"
    if body.burn_after_reading:
        await vault.burn(body.session_id)
        await metering.unregister_session(principal.key_id, body.session_id)
        session_status = "burned"

    elapsed_ms = (time.perf_counter() - started) * 1000
    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/rehydrate",
        characters_processed=len(body.text),
        entities_redacted=replaced,
        processing_time_ms=elapsed_ms,
        session_id=body.session_id,
    )

    return RehydrateResponse(
        session_id=body.session_id,
        text=text,
        tokens_replaced=replaced,
        session_status=session_status,
        usage=UsageOut(
            characters_processed=len(body.text),
            entities_redacted=replaced,
            pages_processed=0,
            processing_time_ms=round(elapsed_ms, 3),
        ),
    )


# ---------------------------------------------------------------------------
# POST /v1/rehydrate/json  (rehidratación recursiva segura para BBDD / n8n)
# ---------------------------------------------------------------------------


@router.post(
    "/rehydrate/json",
    response_model=RehydrateJsonResponse,
    summary="Rehidrata recursivamente un objeto JSON sin romper comillas ni tipos",
    dependencies=[Depends(enforce_rate_limit)],
)
async def rehydrate_json_endpoint(
    body: RehydrateJsonRequest,
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    vault: VaultService = Depends(get_vault_service),
    metering: MeteringService = Depends(get_metering_service),
) -> RehydrateJsonResponse:
    started = time.perf_counter()

    if body.mapping is None and not body.session_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debes proporcionar 'mapping' (de /v1/redact) o 'session_id' (del vault).",
        )

    session_status = "stateless"
    if body.mapping is not None:
        effective_mapping = body.mapping
    else:
        assert body.session_id is not None
        session = await vault.load(body.session_id)
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "Sesión no encontrada o caducada (TTL del vault). "
                    "Vuelve a redactar el documento original."
                ),
            )
        effective_mapping = session.get("map", {})
        session_status = "active"
        if body.burn_after_reading:
            await vault.burn(body.session_id)
            await metering.unregister_session(principal.key_id, body.session_id)
            session_status = "burned"

    restored_data, replaced = service.rehydrate_json(body.data, effective_mapping)
    serialized_len = len(json.dumps(body.data, ensure_ascii=False))
    elapsed_ms = (time.perf_counter() - started) * 1000

    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/rehydrate/json",
        characters_processed=serialized_len,
        entities_redacted=replaced,
        processing_time_ms=elapsed_ms,
        session_id=body.session_id or "stateless",
    )

    return RehydrateJsonResponse(
        data=restored_data,
        tokens_replaced=replaced,
        session_status=session_status,
        usage=UsageOut(
            characters_processed=serialized_len,
            entities_redacted=replaced,
            pages_processed=0,
            processing_time_ms=round(elapsed_ms, 3),
        ),
    )


# ---------------------------------------------------------------------------
# GET /v1/usage/me  (metering visible para el cliente)
# ---------------------------------------------------------------------------


@router.get(
    "/usage/me",
    summary="Consumo acumulado de tu API key",
    dependencies=[Depends(enforce_rate_limit)],
)
async def my_usage(
    principal: ApiKeyPrincipal = Depends(require_api_key),
    metering: MeteringService = Depends(get_metering_service),
    vault: VaultService = Depends(get_vault_service),
) -> Dict[str, Any]:
    settings = get_settings()
    usage = await metering.usage_for(principal.key_id)
    daily = await metering.daily_usage_for(principal.key_id)
    by_type = await metering.entity_breakdown_for(principal.key_id)
    active_sessions = await metering.active_sessions_for(principal.key_id, vault)
    recent_audits = await metering.list_audits(principal.key_id, limit=25)
    return {
        "api_key_id": principal.key_id,
        "usage": usage,
        "daily": daily,
        "by_type": by_type,
        "active_sessions": active_sessions,
        "recent_audits": recent_audits,
        "limits": {
            "rate_limit_per_minute": settings.rate_limit_per_minute,
            "max_text_chars": settings.max_text_chars,
            "max_pdf_mb": settings.max_pdf_mb,
            "vault_ttl_seconds": settings.vault_ttl_seconds,
        },
        "billing": {
            "ready_for": ["stripe-metered-billing", "postgres"],
            "meter_event_name": settings.stripe_meter_event_name,
        },
    }


@router.get(
    "/audit",
    summary="Historial de recibos de auditoría verificables sin PII",
    dependencies=[Depends(enforce_rate_limit)],
)
async def list_audit_receipts(
    limit: int = Query(default=50, ge=1, le=100),
    principal: ApiKeyPrincipal = Depends(require_api_key),
    metering: MeteringService = Depends(get_metering_service),
) -> Dict[str, Any]:
    audits = await metering.list_audits(principal.key_id, limit=limit)
    return {
        "api_key_id": principal.key_id,
        "count": len(audits),
        "audits": audits,
    }


@router.delete(
    "/sessions/{session_id}",
    summary="Destruye manualmente una sesión activa del vault",
    dependencies=[Depends(enforce_rate_limit)],
)
async def burn_session(
    session_id: str,
    principal: ApiKeyPrincipal = Depends(require_api_key),
    metering: MeteringService = Depends(get_metering_service),
    vault: VaultService = Depends(get_vault_service),
) -> Dict[str, Any]:
    if not re.match(r"^sess_[A-Za-z0-9_\-]{6,64}$", session_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Identificador de sesión inválido.",
        )

    session = await vault.load(session_id)
    if session is None:
        await metering.unregister_session(principal.key_id, session_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sesión no encontrada o ya caducada.",
        )

    owner_id = session.get("meta", {}).get("api_key_id")
    if owner_id and owner_id != principal.key_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para destruir esta sesión.",
        )

    burned = await vault.burn(session_id)
    await metering.unregister_session(principal.key_id, session_id)
    return {"ok": burned, "session_id": session_id, "status": "burned"}


# ---------------------------------------------------------------------------
# POST /v1/redact  (Endpoint simple: PDF o Imagen -> redacted_text + mapping)
# ---------------------------------------------------------------------------


@router.post(
    "/redact",
    response_model=RedactDocumentResponse,
    summary="Extrae texto de un PDF o imagen, oculta la PII y devuelve redacted_text + mapping",
    dependencies=[Depends(enforce_rate_limit)],
)
async def redact_document(
    file: UploadFile = File(..., description="PDF o imagen (PNG, JPEG, WEBP, TIFF, BMP)"),
    language: str = Form("es"),
    entities: Optional[str] = Form(default=None),
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    metering: MeteringService = Depends(get_metering_service),
    ocr: OCRService = Depends(get_ocr_service),
) -> RedactDocumentResponse:
    started = time.perf_counter()
    source_type = _detect_source_type(file)
    parsed_entities = _parse_entities_form(entities)

    t_ingest = time.perf_counter()
    if source_type == "image":
        raw_bytes = await _read_validated_bytes(file, language)
        try:
            ocr_text, ocr_engine = ocr.extract_with_info(raw_bytes)
        except OCRError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        if not ocr_text.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El OCR no detectó texto legible en la imagen.",
            )
        pages = [ocr_text]
        ocr_pages = 1
        combined = ocr_text
    else:
        pages, ocr_pages, raw_bytes = await _extract_validated_pdf(
            file, language, ocr=ocr
        )
        ocr_engine = ocr.engine_kind if ocr_pages > 0 else "pymupdf"
        if not any(page.strip() for page in pages):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No se pudo extraer texto del PDF ni mediante OCR local.",
            )
        combined = "\n\n".join(pages)
    ingest_ms = (time.perf_counter() - t_ingest) * 1000
    document_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    t_redact = time.perf_counter()
    result = service.redact(combined, language=language, entities=parsed_entities)
    redact_ms = (time.perf_counter() - t_redact) * 1000

    page_metrics: List[PdfPageMetrics] = []
    chunks = result.redacted_text.split("\n\n") if source_type == "pdf" else [result.redacted_text]
    for index, page_text in enumerate(chunks, start=1):
        page_metrics.append(
            PdfPageMetrics(
                page=index,
                characters=len(pages[index - 1]) if index <= len(pages) else len(page_text),
                entities=len(TOKEN_RE.findall(page_text)),
            )
        )

    elapsed_ms = (time.perf_counter() - started) * 1000
    by_type_counts = _entity_counts(result.entities_found)
    audit_id = new_audit_id()

    receipt = AuditReceipt(
        audit_id=audit_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        endpoint="/v1/redact",
        document_sha256=document_sha256,
        source_type=source_type,
        template="redact_stateless",
        pages_processed=len(pages),
        ocr_pages=ocr_pages,
        ocr_engine=ocr_engine,
        entities_total=result.tokens_used,
        entities_by_type=by_type_counts,
        llm_provider="client-side",
        llm_model="external",
        zero_pii_sent=True,
        tokens_rehydrated=0,
        vault_session_id="stateless",
        vault_cipher="client-managed",
        vault_status="burned",
        burned_at=datetime.now(timezone.utc).isoformat(),
        timings_ms={
            "ingest_ms": round(ingest_ms, 2),
            "redact_ms": round(redact_ms, 2),
            "llm_ms": 0.0,
            "rehydrate_ms": 0.0,
            "total_ms": round(elapsed_ms, 2),
        },
    )
    await metering.record_audit(principal.key_id, receipt)
    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/redact",
        pages_processed=len(pages),
        characters_processed=len(combined),
        entities_redacted=result.tokens_used,
        processing_time_ms=elapsed_ms,
        session_id=audit_id,
        language=language,
        entity_counts=by_type_counts,
    )

    return RedactDocumentResponse(
        redacted_text=result.redacted_text,
        mapping=result.mapping,
        source_type=source_type,
        ocr_engine=ocr_engine,
        ocr_pages=ocr_pages,
        pages=page_metrics,
        entities_found=result.entities_found,
        audit_id=audit_id,
        document_sha256=document_sha256,
        usage=UsageOut(
            characters_processed=len(combined),
            entities_redacted=result.tokens_used,
            pages_processed=len(pages),
            processing_time_ms=round(elapsed_ms, 3),
        ),
    )


# ---------------------------------------------------------------------------
# POST /v1/redact/image  (OCR local + anonimización de PII)
# ---------------------------------------------------------------------------


@router.post(
    "/redact/image",
    response_model=RedactImageResponse,
    summary="Aplica OCR local sobre una imagen y anonimiza la PII con tokens reversibles",
    dependencies=[Depends(enforce_rate_limit)],
)
async def redact_image(
    file: UploadFile = File(..., description="Imagen PNG/JPEG/WEBP/TIFF/BMP"),
    language: str = Form("es"),
    entities: Optional[str] = Form(default=None),
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    vault: VaultService = Depends(get_vault_service),
    metering: MeteringService = Depends(get_metering_service),
    ocr: OCRService = Depends(get_ocr_service),
) -> RedactImageResponse:
    started = time.perf_counter()
    source_type = _detect_source_type(file)
    if source_type != "image":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="El endpoint /v1/redact/image solo acepta imágenes (PNG, JPEG, WEBP, TIFF, BMP).",
        )

    data = await _read_validated_bytes(file, language)
    try:
        extracted_text, ocr_engine = ocr.extract_with_info(data)
    except OCRError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    if not extracted_text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El OCR no detectó texto legible en la imagen.",
        )

    parsed_entities = _parse_entities_form(entities)
    result = service.redact(extracted_text, language=language, entities=parsed_entities)

    session_id = new_session_id()
    await vault.store(
        session_id,
        result.mapping,
        meta={
            "endpoint": "/v1/redact/image",
            "api_key_id": principal.key_id,
            "language": language,
            "engine": result.engine,
            "ocr_engine": ocr_engine,
            "filename": file.filename,
        },
    )

    elapsed_ms = (time.perf_counter() - started) * 1000
    await metering.register_session(
        principal.key_id,
        session_id,
        tokens=result.tokens_used,
        endpoint="/v1/redact/image",
        ttl_seconds=vault.ttl_seconds,
    )
    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/redact/image",
        pages_processed=1,
        characters_processed=len(extracted_text),
        entities_redacted=result.tokens_used,
        processing_time_ms=elapsed_ms,
        session_id=session_id,
        language=language,
        entity_counts=_entity_counts(result.entities_found),
    )

    return RedactImageResponse(
        session_id=session_id,
        redacted_text=result.redacted_text,
        ocr_engine=ocr_engine,
        entities_found=result.entities_found,
        usage=UsageOut(
            characters_processed=len(extracted_text),
            entities_redacted=result.tokens_used,
            pages_processed=1,
            processing_time_ms=round(elapsed_ms, 3),
        ),
    )


# ---------------------------------------------------------------------------
# POST /v1/extract  (PDF o Imagen -> OCR/PyMuPDF -> PII -> LLM -> Rehydrate)
# ---------------------------------------------------------------------------


@router.post(
    "/extract",
    response_model=ExtractResponse,
    summary="Pasarela transparente BYOK: extrae datos de PDFs o imágenes sin exponer PII al LLM",
    dependencies=[Depends(enforce_rate_limit)],
)
async def extract_from_document(
    file: UploadFile = File(..., description="PDF o imagen (PNG, JPEG, WEBP, TIFF, BMP)"),
    template: str = Form(
        default="auto",
        description="Plantilla documental (ES/US): auto | nota_simple | factura | contrato | nomina | identidad | w9 | us_invoice | w2_1099 | custom",
    ),
    fields: Optional[str] = Form(
        default=None,
        description="Campos personalizados (JSON array o separados por coma).",
    ),
    json_schema: Optional[str] = Form(
        default=None,
        description="JSON Schema estricto de salida para mapear columnas de base de datos.",
    ),
    instructions: Optional[str] = Form(
        default=None,
        description="Instrucciones adicionales opcionales.",
    ),
    output_format: str = Form("json", description="Formato de salida: json | markdown"),
    language: str = Form("es"),
    entities: Optional[str] = Form(default=None),
    burn_after_reading: bool = Form(True),
    provider: Optional[str] = Form(default=None),
    model: Optional[str] = Form(default=None),
    llm_base_url: Optional[str] = Form(default=None),
    llm_api_key: Optional[str] = Form(default=None),
    x_llm_provider: Optional[str] = Header(default=None, alias="X-LLM-Provider"),
    x_llm_model: Optional[str] = Header(default=None, alias="X-LLM-Model"),
    x_llm_api_key: Optional[str] = Header(default=None, alias="X-LLM-API-Key"),
    x_llm_base_url: Optional[str] = Header(default=None, alias="X-LLM-Base-URL"),
    principal: ApiKeyPrincipal = Depends(require_api_key),
    service: PresidioService = Depends(get_presidio_service),
    vault: VaultService = Depends(get_vault_service),
    metering: MeteringService = Depends(get_metering_service),
    llm: LLMService = Depends(get_llm_service),
    ocr: OCRService = Depends(get_ocr_service),
) -> ExtractResponse:
    started = time.perf_counter()
    parsed_schema: Optional[Dict[str, Any]] = None
    if json_schema and json_schema.strip():
        if len(json_schema) > 16_384:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="json_schema demasiado grande (máximo 16 KB).",
            )
        try:
            loaded_schema = json.loads(json_schema)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"json_schema debe ser un objeto JSON válido: {exc.msg}",
            ) from exc
        if not isinstance(loaded_schema, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="json_schema debe ser un objeto JSON ({...}).",
            )
        parsed_schema = loaded_schema

    fmt = "json" if parsed_schema is not None else output_format.strip().lower()
    if fmt not in {"json", "markdown"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="output_format debe ser 'json' o 'markdown'.",
        )

    tpl = (template or "auto").strip().lower()
    if tpl != "custom" and tpl not in DOCUMENT_TEMPLATES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Plantilla desconocida: {tpl!r}. Soportadas: "
                f"{', '.join([*DOCUMENT_TEMPLATES.keys(), 'custom'])}"
            ),
        )

    source_type = _detect_source_type(file)
    parsed_entities = _parse_entities_form(entities)
    requested_fields = _parse_entities_form(fields)

    t_ingest_start = time.perf_counter()
    if source_type == "image":
        raw_bytes = await _read_validated_bytes(file, language)
        try:
            ocr_text, ocr_engine = ocr.extract_with_info(raw_bytes)
        except OCRError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        if not ocr_text.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El OCR no detectó texto legible en la imagen.",
            )
        pages = [ocr_text]
        ocr_pages = 1
        combined = f"[OCR Image]\n{ocr_text}" if language == "en" else f"[Imagen OCR]\n{ocr_text}"
    else:
        pages, ocr_pages, raw_bytes = await _extract_validated_pdf(
            file, language, ocr=ocr
        )
        ocr_engine = ocr.engine_kind if ocr_pages > 0 else "pymupdf"
        if not any(page.strip() for page in pages):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No se pudo extraer texto del PDF ni mediante OCR local.",
            )
        page_label = "Page" if language == "en" else "Página"
        combined = "\n\n".join(
            f"[{page_label} {idx}]\n{page}" for idx, page in enumerate(pages, start=1)
        )
    ingest_ms = (time.perf_counter() - t_ingest_start) * 1000
    document_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    t_redact_start = time.perf_counter()
    doc_result = service.redact(combined, language=language, entities=parsed_entities)
    session_id = new_session_id()
    await vault.store(
        session_id,
        doc_result.mapping,
        meta={
            "endpoint": "/v1/extract",
            "api_key_id": principal.key_id,
            "language": language,
            "source_type": source_type,
            "template": tpl,
            "engine": doc_result.engine,
            "document_sha256": document_sha256,
        },
    )
    redact_ms = (time.perf_counter() - t_redact_start) * 1000

    is_en = language == "en"
    if parsed_schema is not None:
        schema_str = json.dumps(parsed_schema, ensure_ascii=False, indent=2)
        fields_instruction = (
            f"Extract data strictly conforming to this exact JSON Schema (preserve all property names and data types):\n{schema_str}"
            if is_en
            else f"Extrae los datos cumpliendo ESTRICTAMENTE este JSON Schema (respeta todos los nombres de campo y tipos de datos):\n{schema_str}"
        )
    elif requested_fields:
        fields_instruction = (
            ("Extract the exact following fields: " if is_en else "Extrae exactamente los siguientes campos: ")
            + ", ".join(requested_fields)
            + "."
        )
    elif tpl == "auto" and is_en:
        fields_instruction = DOCUMENT_AUTO_PROMPT_EN
    else:
        fields_instruction = DOCUMENT_TEMPLATES.get(tpl, DOCUMENT_TEMPLATES["auto"])

    if is_en:
        format_instruction = (
            "Return ONLY a valid JSON object (with no extra text outside the JSON)."
            if fmt == "json"
            else "Return the extracted information organized in clear, concise Markdown."
        )
        extra_notes = (
            f"\nAdditional instructions: {instructions.strip()}"
            if instructions and instructions.strip()
            else ""
        )
        user_prompt = (
            f"Pseudonymized document ({source_type.upper()}):\n\n"
            f"{doc_result.redacted_text}\n\n"
            f"---\nTask:\n{fields_instruction}\n{format_instruction}{extra_notes}"
        )
        sys_prompt = PRIVACY_EXTRACT_SYSTEM_PROMPT_EN
    else:
        format_instruction = (
            "Devuelve ÚNICAMENTE un objeto JSON válido (sin texto adicional fuera del JSON)."
            if fmt == "json"
            else "Devuelve la información organizada en Markdown claro y conciso."
        )
        extra_notes = (
            f"\nInstrucciones adicionales: {instructions.strip()}"
            if instructions and instructions.strip()
            else ""
        )
        user_prompt = (
            f"Documento ({source_type.upper()}) pseudonimizado:\n\n"
            f"{doc_result.redacted_text}\n\n"
            f"---\nTarea:\n{fields_instruction}\n{format_instruction}{extra_notes}"
        )
        sys_prompt = PRIVACY_EXTRACT_SYSTEM_PROMPT

    llm_messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]

    effective_provider = x_llm_provider or provider
    effective_model = x_llm_model or model
    effective_base_url = x_llm_base_url or llm_base_url
    effective_api_key = x_llm_api_key or llm_api_key

    t_llm_start = time.perf_counter()
    try:
        llm_res = await llm.complete(
            messages=llm_messages,
            provider=effective_provider,
            model=effective_model,
            base_url=effective_base_url,
            api_key=effective_api_key,
        )
    except LLMConfigError as exc:
        await vault.burn(session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except LLMUpstreamError as exc:
        await vault.burn(session_id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc
    llm_ms = (time.perf_counter() - t_llm_start) * 1000

    t_rehyd_start = time.perf_counter()
    if fmt == "json":
        parsed_llm_json = _parse_json_output(llm_res.content)
        if parsed_llm_json is not None:
            extracted_data, replaced = service.rehydrate_json(
                parsed_llm_json, doc_result.mapping
            )
            extracted_text = json.dumps(extracted_data, ensure_ascii=False, indent=2)
        else:
            extracted_text, replaced = service.rehydrate(
                llm_res.content, doc_result.mapping
            )
            extracted_data = None
    else:
        extracted_text, replaced = service.rehydrate(llm_res.content, doc_result.mapping)
        extracted_data = None

    session_status = "active"
    burned_at: Optional[str] = None
    if burn_after_reading:
        await vault.burn(session_id)
        session_status = "burned"
        burned_at = datetime.now(timezone.utc).isoformat()
    else:
        await metering.register_session(
            principal.key_id,
            session_id,
            tokens=doc_result.tokens_used,
            endpoint="/v1/extract",
            ttl_seconds=vault.ttl_seconds,
        )
    rehydrate_ms = (time.perf_counter() - t_rehyd_start) * 1000

    split_pattern = (
        r"\n\n(?=\[(?:Página|Page) \d+\]\n)"
        if source_type == "pdf"
        else r"\n\n(?=\[(?:Imagen OCR|OCR Image)\]\n)"
    )
    page_chunks = re.split(split_pattern, doc_result.redacted_text)
    page_metrics: List[PdfPageMetrics] = []
    for index, page_text in enumerate(page_chunks, start=1):
        page_metrics.append(
            PdfPageMetrics(
                page=index,
                characters=len(pages[index - 1]) if index <= len(pages) else len(page_text),
                entities=len(TOKEN_RE.findall(page_text)),
            )
        )

    elapsed_ms = (time.perf_counter() - started) * 1000
    by_type_counts = _entity_counts(doc_result.entities_found)

    receipt = AuditReceipt(
        audit_id=new_audit_id(),
        timestamp=datetime.now(timezone.utc).isoformat(),
        endpoint="/v1/extract",
        document_sha256=document_sha256,
        source_type=source_type,
        template=tpl,
        pages_processed=len(pages),
        ocr_pages=ocr_pages,
        ocr_engine=ocr_engine,
        entities_total=doc_result.tokens_used,
        entities_by_type=by_type_counts,
        llm_provider=llm_res.provider,
        llm_model=llm_res.model,
        zero_pii_sent=True,
        tokens_rehydrated=replaced,
        vault_session_id=session_id,
        vault_cipher="AES-256-GCM",
        vault_status=session_status,
        burned_at=burned_at,
        timings_ms={
            "ingest_ms": round(ingest_ms, 2),
            "redact_ms": round(redact_ms, 2),
            "llm_ms": round(llm_ms, 2),
            "rehydrate_ms": round(rehydrate_ms, 2),
            "total_ms": round(elapsed_ms, 2),
        },
    )

    await metering.record_audit(principal.key_id, receipt)
    await metering.record(
        api_key_id=principal.key_id,
        endpoint="/v1/extract",
        pages_processed=len(pages),
        characters_processed=len(combined),
        entities_redacted=doc_result.tokens_used,
        processing_time_ms=elapsed_ms,
        session_id=session_id,
        language=language,
        entity_counts=by_type_counts,
    )

    return ExtractResponse(
        session_id=session_id,
        session_status=session_status,
        source_type=source_type,
        template=tpl,
        ocr_engine=ocr_engine,
        ocr_pages=ocr_pages,
        output_format=fmt,
        extracted_text=extracted_text,
        extracted_data=extracted_data,
        redacted_document=doc_result.redacted_text,
        redacted_output=llm_res.content,
        pages=page_metrics,
        entities_found=doc_result.entities_found,
        tokens_replaced=replaced,
        provider=llm_res.provider,
        model=llm_res.model,
        usage=UsageOut(
            characters_processed=len(combined),
            entities_redacted=doc_result.tokens_used,
            pages_processed=len(pages),
            processing_time_ms=round(elapsed_ms, 3),
        ),
        audit=AuditReceiptOut(**asdict(receipt)),
    )