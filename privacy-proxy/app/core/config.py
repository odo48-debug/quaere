"""Configuración centralizada con pydantic-settings v2 (prefijo PP_)."""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Aplicación ---
    app_name: str = "Quaere"
    app_description: str = (
        "Quaere — API de anonimización/pseudonimización reversible de PII "
        "(SSN, EIN, ITIN, ABA Routing, DNI/NIE, CIF, IBAN, emails, teléfonos, tarjetas, personas, lugares) "
        "antes de enviar documentos o texto a cualquier LLM."
    )
    api_version: str = "1.0.0"
    environment: str = "dev"  # dev | staging | prod

    # --- Servidor ---
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"

    # --- Seguridad y monetización ---
    api_keys: str = "pp-dev-key-0001,pp-dev-key-0002"
    # Clave AES-256-GCM del vault: 32 bytes en hex (64 caracteres).
    vault_encryption_key: str = ""
    max_pdf_mb: int = 25
    max_text_chars: int = 100_000
    rate_limit_per_minute: int = 120
    cors_origins: str = ""
    require_real_redis: bool = True
    allow_dev_keys_in_prod: bool = False

    # --- Vault efímero (Redis) ---
    redis_url: str = "redis://localhost:6379/0"
    vault_ttl_seconds: int = 900  # 15 minutos (Zero-Data Retention)
    vault_key_prefix: str = "pp:vault"

    # --- NLP / ONNX PII (Piiranha-v1 INT8) ---
    onnx_model_dir: str = "/app/models/piiranha"
    onnx_score_threshold: float = 0.65
    spacy_model_es: str = "es_core_news_sm"
    spacy_model_en: str = "en_core_web_sm"
    default_language: str = "es"
    supported_languages: str = "es,en"

    # --- Metering / Billing ---
    metering_backend: str = "log"  # log | postgres | stripe-metered (futuro)
    stripe_meter_event_name: str = "quaere_requests"
    usage_retention_days: int = 30

    # --- LLM real (Anthropic / OpenAI-compatible) ---
    llm_base_url: str = ""  # ej: https://api.anthropic.com/v1 | https://api.openai.com/v1
    llm_api_key: str = ""
    llm_model: str = ""  # ej: claude-haiku-5-5 | gpt-4o-mini | llama3.1
    llm_max_tokens: int = 4096
    llm_timeout_seconds: float = 60.0
    llm_temperature: float = 0.1

    # --- Propiedades derivadas ---
    @property
    def api_key_list(self) -> List[str]:
        return [k.strip() for k in self.api_keys.split(",") if k.strip()]

    @property
    def supported_language_list(self) -> List[str]:
        return [lang.strip() for lang in self.supported_languages.split(",") if lang.strip()]

    @property
    def spacy_models(self) -> List[str]:
        return [self.spacy_model_es, self.spacy_model_en]

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()