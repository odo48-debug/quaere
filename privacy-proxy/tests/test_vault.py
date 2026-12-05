"""Tests del Vault: cifrado AES-256-GCM y ciclo de vida con TTL."""

from __future__ import annotations

import asyncio
import hashlib

import pytest

from app.core.redis_client import MemoryRedis, RedisBackend
from app.core.security import VaultCipher, api_key_fingerprint, new_session_id
from app.services.vault_service import VaultService


def _dev_key() -> bytes:
    return hashlib.sha256(b"privacy-proxy:dev:vault-key:v1").digest()


@pytest.fixture()
def cipher() -> VaultCipher:
    return VaultCipher(_dev_key())


@pytest.fixture()
def vault(cipher) -> VaultService:
    backend = RedisBackend(client=MemoryRedis(), kind="memory")
    return VaultService(redis=backend, cipher=cipher, ttl_seconds=900)


class TestCipher:
    def test_roundtrip(self, cipher: VaultCipher) -> None:
        payload = '{"[PERSON_1]": "Juan Pérez", "[DNI_1]": "12345678Z"}'
        encrypted = cipher.encrypt(payload)
        assert encrypted != payload
        assert "Juan" not in encrypted  # el PII nunca viaja en claro
        assert cipher.decrypt(encrypted) == payload

    def test_non_deterministic_nonce(self, cipher: VaultCipher) -> None:
        assert cipher.encrypt("hola") != cipher.encrypt("hola")

    def test_tampered_payload_fails(self, cipher: VaultCipher) -> None:
        encrypted = cipher.encrypt("secreto")
        corrupted = encrypted[:-4] + ("AAAA" if not encrypted.endswith("AAAA") else "BBBB")
        with pytest.raises(Exception):
            cipher.decrypt(corrupted)

    def test_key_fingerprint_stable(self) -> None:
        assert api_key_fingerprint("abc") == api_key_fingerprint("abc")
        assert api_key_fingerprint("abc") != api_key_fingerprint("abd")

    def test_session_ids_unique(self) -> None:
        ids = {new_session_id() for _ in range(100)}
        assert len(ids) == 100
        assert all(i.startswith("sess_") for i in ids)


class TestVaultService:
    def test_store_load_burn(self, vault: VaultService) -> None:
        async def scenario() -> None:
            mapping = {"[DNI_1]": "12345678Z", "[IBAN_1]": "ES4721000413180002180002"}
            session = new_session_id()

            await vault.store(session, mapping, meta={"endpoint": "/v1/redact/text"})
            loaded = await vault.load(session)
            assert loaded is not None
            assert loaded["map"] == mapping
            assert loaded["meta"]["endpoint"] == "/v1/redact/text"

            # En Redis el valor está cifrado: nada de PII en claro.
            raw = await vault.redis.client.get(vault._key(session))
            assert "12345678Z" not in raw

            assert await vault.burn(session) is True
            assert await vault.load(session) is None

        asyncio.run(scenario())

    def test_unknown_session(self, vault: VaultService) -> None:
        assert asyncio.run(vault.load("sess_inexistente")) is None

    def test_ttl_applied(self, vault: VaultService) -> None:
        async def scenario() -> int:
            session = new_session_id()
            await vault.store(session, {"[PERSON_1]": "Ana"})
            return await vault.ttl(session)

        ttl = asyncio.run(scenario())
        assert 0 < ttl <= 900