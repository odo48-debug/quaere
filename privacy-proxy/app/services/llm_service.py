"""LLM Service: pasarela LLM-agnóstica (BYOK) para Anthropic y APIs OpenAI-compat.

Privacy Proxy actúa como middleware de privacidad entre los documentos de la
empresa y el modelo que esta utilice (Anthropic Claude, OpenAI, Azure OpenAI,
Gemini, Groq, Mistral, OpenRouter u Ollama/vLLM privado). Las credenciales
pasadas por cabecera (`X-LLM-*`) se usan solo en tránsito y jamás se persisten.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from ..core.config import Settings
from ..core.logging import get_logger

logger = get_logger("privacy_proxy.llm")

ANTHROPIC_VERSION = "2023-06-01"

KNOWN_LLM_PROVIDERS: Dict[str, str] = {
    "anthropic": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}

DEV_ONLY_PROVIDERS: Dict[str, str] = {
    "ollama": "http://localhost:11434/v1",
}

PRIVACY_EXTRACT_SYSTEM_PROMPT = (
    "Eres un motor especializado en extracción estructurada de datos desde documentos "
    "PDF e imágenes procesadas por OCR en español e inglés. "
    "Por política de privacidad Zero-Data Retention, el texto del documento que recibes "
    "ha sido pseudonimizado con marcadores deterministas entre corchetes como "
    "[PERSON_1], [DNI_1], [NIE_1], [CIF_1], [IBAN_1], [CCC_1], [SSN_1], [ITIN_1], "
    "[EIN_1], [ROUTING_1], [EMAIL_1], [PHONE_1], [CARD_1] o [LOC_1]. "
    "REGLA CRÍTICA: Trata cada marcador como el dato real al que representa y conserva "
    "los marcadores EXACTAMENTE tal como aparecen (con corchetes, mayúsculas y número, "
    "sin modificarlos, traducirlos ni censurarlos) en los campos extraídos. "
    "Si el documento no contiene alguno de los campos solicitados, usa null (en JSON) "
    "o indica 'No consta' (en Markdown) sin inventar valores."
)

PRIVACY_EXTRACT_SYSTEM_PROMPT_EN = (
    "You are a specialized engine for structured data extraction from PDF documents "
    "and OCR-processed images in English and Spanish. "
    "Under our Zero-Data Retention privacy policy, all PII in the document text has been "
    "pseudonymized with deterministic bracketed placeholders such as "
    "[PERSON_1], [SSN_1], [ITIN_1], [EIN_1], [ROUTING_1], [EMAIL_1], [PHONE_1], "
    "[CARD_1], [LOC_1], [DNI_1], or [IBAN_1]. "
    "CRITICAL RULE: Treat each placeholder as the real entity it represents and preserve "
    "all placeholders EXACTLY as they appear (with brackets, uppercase letters, and index, "
    "without altering, translating, or redacting them) in every extracted field. "
    "If a requested field is absent from the document, return null (in JSON) or "
    "'Not stated' (in Markdown) without inventing values."
)


class LLMConfigError(Exception):
    """Configuración o URL de proveedor LLM inválida o incompleta."""


class LLMUpstreamError(Exception):
    """Error HTTP o de red al invocar el proveedor LLM."""


@dataclass(frozen=True)
class LLMResult:
    content: str
    provider: str
    model: str
    usage: Dict[str, Any]


def infer_provider_name(base_url: str, model: str, explicit_provider: Optional[str] = None) -> str:
    if explicit_provider and explicit_provider.strip():
        return explicit_provider.strip().lower()
    lower_base = base_url.lower()
    for name, url in {**KNOWN_LLM_PROVIDERS, **DEV_ONLY_PROVIDERS}.items():
        if urlparse(url).netloc and urlparse(url).netloc in lower_base:
            return name
    if "anthropic.com" in lower_base or lower_base.endswith("/messages"):
        return "anthropic"
    if not lower_base and model.lower().startswith("claude-"):
        return "anthropic"
    if "localhost:11434" in lower_base or "127.0.0.1:11434" in lower_base:
        return "ollama"
    return "custom"


def is_anthropic_provider(base_url: str, model: str, provider: str = "") -> bool:
    if provider == "anthropic":
        return True
    lower_base = base_url.lower()
    if "anthropic.com" in lower_base or lower_base.endswith("/messages"):
        return True
    return not lower_base and model.lower().startswith("claude-")


def validate_llm_base_url(base_url: str, environment: str) -> str:
    """Valida el esquema y bloquea SSRF hacia redes internas en producción."""
    parsed = urlparse(base_url)
    scheme = (parsed.scheme or "").lower()
    hostname = (parsed.hostname or "").strip().lower()

    if scheme not in {"http", "https"} or not hostname:
        raise LLMConfigError(f"URL de proveedor LLM inválida: {base_url!r}")

    if environment == "prod":
        if scheme != "https":
            raise LLMConfigError(
                "En producción X-LLM-Base-URL debe usar obligatoriamente HTTPS."
            )
        if hostname in {"localhost", "ip6-localhost"} or hostname.endswith(
            (".local", ".internal", ".localhost")
        ):
            raise LLMConfigError(
                "Host local o interno no permitido para X-LLM-Base-URL en producción."
            )
        try:
            ip = ipaddress.ip_address(hostname)
        except ValueError:
            ip = None
        if ip is not None and (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise LLMConfigError(
                "Direcciones IP privadas o reservadas no están permitidas en producción."
            )

    return base_url.rstrip("/")


def _anthropic_endpoint(base_url: str) -> str:
    clean = base_url.rstrip("/")
    if clean.endswith("/messages"):
        return clean
    if clean.endswith("/v1"):
        return f"{clean}/messages"
    return f"{clean}/v1/messages"


def _prepare_anthropic_messages(
    messages: List[Dict[str, str]],
) -> tuple[str, List[Dict[str, str]]]:
    """Extrae system prompts y fusiona turnos consecutivos del mismo rol."""
    system_parts: List[str] = []
    merged: List[Dict[str, str]] = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            if content:
                system_parts.append(content)
            continue
        norm_role = "assistant" if role == "assistant" else "user"
        if merged and merged[-1]["role"] == norm_role:
            merged[-1]["content"] = f"{merged[-1]['content']}\n\n{content}"
        else:
            merged.append({"role": norm_role, "content": content})
    return "\n\n".join(system_parts), merged


class LLMService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def resolve(
        self,
        *,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> tuple[str, str, str, str]:
        """Resuelve `(provider, base_url, api_key, model)` priorizando BYOK."""
        prov = (provider or "").strip().lower()
        resolved_model = (
            (model.strip() if model else "")
            or self.settings.llm_model.strip()
        )

        raw_base = (base_url.strip() if base_url else "").rstrip("/")
        if not raw_base and prov:
            if prov in KNOWN_LLM_PROVIDERS:
                raw_base = KNOWN_LLM_PROVIDERS[prov]
            elif prov in DEV_ONLY_PROVIDERS:
                if self.settings.environment == "prod":
                    raise LLMConfigError(
                        f"El proveedor local '{prov}' no está disponible en entorno prod."
                    )
                raw_base = DEV_ONLY_PROVIDERS[prov]
            elif prov != "custom":
                raise LLMConfigError(
                    f"Proveedor LLM desconocido: {prov!r}. Soportados: "
                    f"{', '.join([*KNOWN_LLM_PROVIDERS.keys(), 'custom'])}"
                )

        if not raw_base:
            raw_base = self.settings.llm_base_url.strip().rstrip("/")
        if not raw_base and resolved_model.lower().startswith("claude-"):
            raw_base = KNOWN_LLM_PROVIDERS["anthropic"]

        resolved_key = (
            (api_key.strip() if api_key else "")
            or self.settings.llm_api_key.strip()
        )

        if not raw_base or not resolved_model:
            raise LLMConfigError(
                "Indica el modelo LLM de tu empresa mediante las cabeceras "
                "X-LLM-Provider (o X-LLM-Base-URL), X-LLM-Model y X-LLM-API-Key."
            )

        validated_base = validate_llm_base_url(raw_base, self.settings.environment)
        resolved_provider = infer_provider_name(validated_base, resolved_model, prov or None)
        return resolved_provider, validated_base, resolved_key, resolved_model

    async def _post_json(
        self,
        endpoint: str,
        headers: Dict[str, str],
        payload: Dict[str, Any],
        base_url: str,
    ) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.llm_timeout_seconds
            ) as client:
                response = await client.post(endpoint, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMUpstreamError(
                f"Tiempo de espera agotado al consultar el LLM ({self.settings.llm_timeout_seconds}s)."
            ) from exc
        except httpx.RequestError as exc:
            raise LLMUpstreamError(
                f"Error de red al conectar con el LLM ({base_url}): {exc}"
            ) from exc

        if response.status_code >= 400:
            detail = response.text[:400]
            try:
                err_json = response.json()
                if isinstance(err_json, dict):
                    err = err_json.get("error")
                    if isinstance(err, dict) and err.get("message"):
                        detail = str(err["message"])
                    elif err_json.get("detail"):
                        detail = str(err_json["detail"])
            except Exception:
                pass
            raise LLMUpstreamError(
                f"El proveedor LLM devolvió HTTP {response.status_code}: {detail}"
            )

        return response.json()

    async def complete(
        self,
        *,
        messages: List[Dict[str, str]],
        provider: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> LLMResult:
        resolved_provider, resolved_base, resolved_key, resolved_model = self.resolve(
            provider=provider, model=model, base_url=base_url, api_key=api_key
        )
        temp = self.settings.llm_temperature if temperature is None else temperature

        if is_anthropic_provider(resolved_base, resolved_model, resolved_provider):
            if not resolved_key:
                raise LLMConfigError(
                    "Anthropic requiere X-LLM-API-Key (tu clave sk-ant-...)."
                )
            endpoint = _anthropic_endpoint(resolved_base)
            system_prompt, anthropic_messages = _prepare_anthropic_messages(messages)
            headers = {
                "content-type": "application/json",
                "anthropic-version": ANTHROPIC_VERSION,
                "x-api-key": resolved_key,
            }
            payload: Dict[str, Any] = {
                "model": resolved_model,
                "max_tokens": self.settings.llm_max_tokens,
                "messages": anthropic_messages,
            }
            if temperature is not None:
                payload["temperature"] = temperature
            if system_prompt:
                payload["system"] = system_prompt

            data = await self._post_json(endpoint, headers, payload, resolved_base)
            blocks = data.get("content") or []
            content = "".join(
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
            if not content:
                raise LLMUpstreamError(
                    "Anthropic no devolvió texto en el campo content."
                )
        else:
            endpoint = (
                resolved_base
                if resolved_base.endswith("/chat/completions")
                else f"{resolved_base}/chat/completions"
            )
            headers = {"Content-Type": "application/json"}
            if resolved_key:
                headers["Authorization"] = f"Bearer {resolved_key}"
            payload = {
                "model": resolved_model,
                "messages": messages,
                "temperature": temp,
            }
            data = await self._post_json(endpoint, headers, payload, resolved_base)
            choices = data.get("choices") or []
            if not choices:
                raise LLMUpstreamError(
                    "El proveedor LLM no devolvió ninguna respuesta en choices."
                )
            message = choices[0].get("message") or {}
            raw_content = message.get("content", "")
            if isinstance(raw_content, list):
                content = "".join(
                    part.get("text", "")
                    for part in raw_content
                    if isinstance(part, dict)
                )
            else:
                content = str(raw_content)

        logger.info(
            "llm.completed",
            extra={
                "event_data": {
                    "provider": resolved_provider,
                    "model": data.get("model") or resolved_model,
                    "reply_chars": len(content),
                }
            },
        )
        return LLMResult(
            content=content,
            provider=resolved_provider,
            model=str(data.get("model") or resolved_model),
            usage=data.get("usage") or {},
        )
