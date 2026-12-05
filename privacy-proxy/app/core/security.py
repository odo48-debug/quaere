"""Seguridad: cifrado AES-256-GCM del vault, huella de API keys e IDs de sesión.

El mapa de desencriptación (token -> valor original) NUNCA se guarda en claro:
se cifra con AES-256-GCM antes de tocar Redis.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import Settings


class VaultCipher:
    """Cifrado autenticado AES-256-GCM.

    Formato del payload: base64url( nonce(12B) || ciphertext || tag(16B) ).
    """

    NONCE_SIZE = 12

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("AES-256-GCM requiere una clave de exactamente 32 bytes")
        self._aesgcm = AESGCM(key)

    @classmethod
    def from_settings(cls, settings: Settings) -> "VaultCipher":
        raw = (settings.vault_encryption_key or "").strip()
        if raw:
            try:
                key = bytes.fromhex(raw)
            except ValueError as exc:
                raise ValueError(
                    "PP_VAULT_ENCRYPTION_KEY debe ser hexadecimal (64 caracteres = 32 bytes)"
                ) from exc
            if len(key) != 32:
                raise ValueError(
                    "PP_VAULT_ENCRYPTION_KEY debe representar 32 bytes (64 caracteres hex)"
                )
            return cls(key)
        if settings.environment == "prod":
            raise RuntimeError(
                "PP_VAULT_ENCRYPTION_KEY es obligatoria en producción. "
                "Genera una con: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        # Fallback determinista SOLO para desarrollo: permite arrancar sin
        # configuración, pero todas las instancias dev comparten la misma clave.
        return cls(hashlib.sha256(b"privacy-proxy:dev:vault-key:v1").digest())

    def encrypt(self, plaintext: str, aad: Optional[bytes] = None) -> str:
        nonce = os.urandom(self.NONCE_SIZE)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def decrypt(self, payload: str, aad: Optional[bytes] = None) -> str:
        try:
            blob = base64.urlsafe_b64decode(payload.encode("ascii"))
        except Exception as exc:  # payload corrupto
            raise ValueError("Payload del vault corrupto") from exc
        nonce, ciphertext = blob[: self.NONCE_SIZE], blob[self.NONCE_SIZE :]
        return self._aesgcm.decrypt(nonce, ciphertext, aad).decode("utf-8")


def api_key_fingerprint(api_key: str) -> str:
    """Identificador estable y no reversible de una API key (para logs/metering)."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]


def new_session_id() -> str:
    """ID de sesión criptográficamente aleatorio, p. ej. `sess_Xk3...`."""
    return f"sess_{secrets.token_urlsafe(18)}"


def generate_vault_key_hex() -> str:
    """Utilidad para generar una PP_VAULT_ENCRYPTION_KEY nueva."""
    return secrets.token_hex(32)