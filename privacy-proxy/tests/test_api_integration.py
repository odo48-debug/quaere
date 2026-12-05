"""Tests de integración del ciclo completo vía API HTTP.

PDF/Texto con datos reales españoles -> Anonimización -> Simulación de
respuesta de LLM -> Rehidratación exacta.
"""

from __future__ import annotations

import io

import pytest

from .conftest import AUTH_HEADERS, SAMPLE_TEXT


class TestAuth:
    def test_missing_api_key_returns_401(self, client) -> None:
        response = client.post("/v1/redact/text", json={"text": "hola"})
        assert response.status_code == 401

    def test_invalid_api_key_returns_401(self, client) -> None:
        response = client.post(
            "/v1/redact/text",
            json={"text": "hola"},
            headers={"X-API-Key": "no-valida"},
        )
        assert response.status_code == 401

    def test_health_without_auth(self, client) -> None:
        response = client.get("/health")
        assert response.status_code in (200, 503)
        body = response.json()
        assert body["service"]
        assert "nlp" in body and "redis" in body and "vault" in body


class TestRedactText:
    def test_full_cycle_text(self, client) -> None:
        # 1) Redactar
        response = client.post(
            "/v1/redact/text",
            json={"text": SAMPLE_TEXT, "language": "es"},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 200
        data = response.json()
        session_id = data["session_id"]
        assert session_id.startswith("sess_")
        assert data["usage"]["characters_processed"] == len(SAMPLE_TEXT)
        assert data["usage"]["entities_redacted"] >= 6

        redacted = data["redacted_text"]
        for secret in ("12345678Z", "X1234567L", "A46103834", "juan.perez@example.com", "0200051332"):
            assert secret not in redacted
        assert "[DNI_1]" in redacted and "[IBAN_1]" in redacted

        # entities_found no filtra valores originales
        for token, info in data["entities_found"].items():
            assert token.startswith("[") and token.endswith("]")
            assert "entity_type" in info and "occurrences" in info
            assert info.get("value") is None

        # 2) Simular respuesta del LLM usando los tokens emitidos
        llm_response = (
            "El cliente con DNI [DNI_1] y NIE [NIE_1] pertenece a la empresa "
            "[CIF_1]. Domiciliar el recibo en [IBAN_1] y avisar a [EMAIL_1]."
        )

        # 3) Rehidratar (burn_after_reading=True por defecto)
        response = client.post(
            "/v1/rehydrate",
            json={"session_id": session_id, "text": llm_response},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 200
        rehydrated = response.json()
        assert rehydrated["session_status"] == "burned"
        assert rehydrated["tokens_replaced"] == 5
        assert "12345678Z" in rehydrated["text"]
        assert "X1234567L" in rehydrated["text"]
        assert "A46103834" in rehydrated["text"]
        assert "ES47 2100 0413 1800 0218 0002" in rehydrated["text"]
        assert "juan.perez@example.com" in rehydrated["text"]
        assert "[DNI_1]" not in rehydrated["text"]

        # 4) La sesión quemada ya no se puede usar
        response = client.post(
            "/v1/rehydrate",
            json={"session_id": session_id, "text": llm_response},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 404

    def test_rehydrate_without_burn_keeps_session(self, client) -> None:
        data = client.post(
            "/v1/redact/text", json={"text": SAMPLE_TEXT}, headers=AUTH_HEADERS
        ).json()
        session_id = data["session_id"]

        first = client.post(
            "/v1/rehydrate",
            json={
                "session_id": session_id,
                "text": "DNI [DNI_1]",
                "burn_after_reading": False,
            },
            headers=AUTH_HEADERS,
        ).json()
        assert first["session_status"] == "active"
        assert "12345678Z" in first["text"]

        second = client.post(
            "/v1/rehydrate",
            json={"session_id": session_id, "text": "Otra vez [DNI_1]"},
            headers=AUTH_HEADERS,
        )
        assert second.status_code == 200
        assert "12345678Z" in second.json()["text"]

    def test_rehydrate_unknown_session_404(self, client) -> None:
        response = client.post(
            "/v1/rehydrate",
            json={"session_id": "sess_abcdefghijklmn", "text": "[DNI_1]"},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 404

    def test_validation_errors(self, client) -> None:
        assert (
            client.post("/v1/redact/text", json={"text": ""}, headers=AUTH_HEADERS).status_code
            == 422
        )
        assert (
            client.post(
                "/v1/redact/text",
                json={"text": "hola", "language": "fr"},
                headers=AUTH_HEADERS,
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/v1/rehydrate",
                json={"session_id": "malo", "text": "[DNI_1]"},
                headers=AUTH_HEADERS,
            ).status_code
            == 422
        )


class TestRedactPdf:
    @staticmethod
    def _build_pdf() -> bytes:
        try:
            import fitz
        except ImportError:
            pytest.skip("PyMuPDF no instalado en este entorno")
        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), f"Cliente: Juan Perez\n{SAMPLE_TEXT}", fontsize=11)
        page2 = document.new_page()
        page2.insert_text(
            (72, 72),
            "Continuacion: el DNI 12345678Z vuelve a aparecer en pagina 2 "
            "y el email juan.perez@example.com.",
            fontsize=11,
        )
        buffer = io.BytesIO()
        document.save(buffer)
        document.close()
        return buffer.getvalue()

    def test_full_cycle_pdf(self, client) -> None:
        pdf_bytes = self._build_pdf()
        response = client.post(
            "/v1/redact/pdf",
            files={"file": ("expediente.pdf", pdf_bytes, "application/pdf")},
            data={"language": "es"},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["usage"]["pages_processed"] == 2
        assert len(data["pages"]) == 2

        redacted = data["redacted_text"]
        assert "12345678Z" not in redacted
        assert "[DNI_1]" in redacted
        # Coherencia entre páginas: el DNI repetido usa el MISMO token.
        assert redacted.count("[DNI_1]") >= 2

        session_id = data["session_id"]
        llm_response = "El titular [DNI_1] de [CIF_1] solicitó revisión."
        rehydrated = client.post(
            "/v1/rehydrate",
            json={"session_id": session_id, "text": llm_response},
            headers=AUTH_HEADERS,
        ).json()
        assert "12345678Z" in rehydrated["text"]
        assert "A46103834" in rehydrated["text"]

    def test_rejects_non_pdf(self, client) -> None:
        response = client.post(
            "/v1/redact/pdf",
            files={"file": ("notas.txt", b"hola", "text/plain")},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 415

    def test_rejects_empty_file(self, client) -> None:
        response = client.post(
            "/v1/redact/pdf",
            files={"file": ("vacio.pdf", b"", "application/pdf")},
            headers=AUTH_HEADERS,
        )
        assert response.status_code == 400


class TestUsage:
    def test_usage_me_tracks_daily_types_and_sessions(self, client) -> None:
        redact = client.post(
            "/v1/redact/text", json={"text": SAMPLE_TEXT}, headers=AUTH_HEADERS
        ).json()
        session_id = redact["session_id"]

        response = client.get("/v1/usage/me", headers=AUTH_HEADERS)
        assert response.status_code == 200
        body = response.json()
        assert body["usage"].get("calls", 0) >= 1
        assert body["usage"].get("redactions", 0) >= 1
        assert body["billing"]["ready_for"]
        assert len(body["daily"]) == 1
        assert body["by_type"]["ES_DNI"] >= 1
        assert any(s["id"] == session_id for s in body["active_sessions"])

        # Destrucción manual de sesión desde dashboard/API
        burn = client.delete(f"/v1/sessions/{session_id}", headers=AUTH_HEADERS)
        assert burn.status_code == 200
        assert burn.json()["status"] == "burned"

        after = client.get("/v1/usage/me", headers=AUTH_HEADERS).json()
        assert all(s["id"] != session_id for s in after["active_sessions"])
        assert client.delete(f"/v1/sessions/{session_id}", headers=AUTH_HEADERS).status_code == 404


class _StubLLMService:
    """Simula un proveedor LLM capturando exactamente lo que recibe."""

    def __init__(self) -> None:
        self.calls: list[list[dict[str, str]]] = []
        self.last_headers: dict[str, Any] = {}

    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        provider=None,
        model=None,
        base_url=None,
        api_key=None,
        temperature=None,
    ):
        from app.services.llm_service import LLMResult

        self.calls.append(messages)
        self.last_headers = {
            "provider": provider,
            "model": model,
            "base_url": base_url,
            "api_key": api_key,
        }
        content = '{"dni": "[DNI_1]", "iban": "[IBAN_1]", "email": "[EMAIL_1]"}'
        return LLMResult(
            content=content,
            provider=provider or "anthropic",
            model=model or "stub-model",
            usage={},
        )


class _StubOCRService:
    """Simula un motor OCR local para tests deterministas y rápidos."""

    engine_kind = "stub-ocr"

    def extract_text(self, image_bytes: bytes) -> str:
        return "Titular: Juan Perez\nDNI: 12345678Z\nIBAN: ES47 2100 0413 1800 0218 0002\nEmail: juan.perez@example.com"

    def extract_with_info(self, image_bytes: bytes):
        return self.extract_text(image_bytes), self.engine_kind


class TestImageAndDocumentExtraction:
    def test_stateless_redact_returns_text_and_mapping_for_client_llm(self, client) -> None:
        pdf_bytes = TestRedactPdf._build_pdf()
        res = client.post(
            "/v1/redact",
            files={"file": ("nota_simple.pdf", pdf_bytes, "application/pdf")},
            data={"language": "es"},
            headers=AUTH_HEADERS,
        )
        assert res.status_code == 200
        body = res.json()
        texto = body["redacted_text"]
        tabla = body["mapping"]

        assert "12345678Z" not in texto
        assert "[DNI_1]" in texto
        assert tabla["[DNI_1]"] == "12345678Z"
        assert body["source_type"] == "pdf"
        assert body["audit_id"].startswith("aud_")
        assert len(body["document_sha256"]) == 64

        # Flujo del cliente: envía solo `texto` a su LLM y restaura con `tabla`
        respuesta_llm = "Titular con DNI [DNI_1] y cuenta [IBAN_1]."
        for etiqueta, valor in tabla.items():
            respuesta_llm = respuesta_llm.replace(etiqueta, valor)
        assert "12345678Z" in respuesta_llm
        assert "ES47 2100 0413 1800 0218 0002" in respuesta_llm

    def test_redact_image_and_rehydrate(self, client) -> None:
        from app.api.deps import set_ocr_service

        set_ocr_service(_StubOCRService())
        try:
            res = client.post(
                "/v1/redact/image",
                files={"file": ("dni.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
                data={"language": "es"},
                headers=AUTH_HEADERS,
            )
            assert res.status_code == 200
            body = res.json()
            assert body["ocr_engine"] == "stub-ocr"
            assert "12345678Z" not in body["redacted_text"]
            assert "[DNI_1]" in body["redacted_text"]
            assert "[IBAN_1]" in body["redacted_text"]

            rehyd = client.post(
                "/v1/rehydrate",
                json={"session_id": body["session_id"], "text": "DNI [DNI_1]"},
                headers=AUTH_HEADERS,
            )
            assert rehyd.status_code == 200
            assert "12345678Z" in rehyd.json()["text"]
        finally:
            set_ocr_service(None)

    def test_extract_pdf_never_leaks_pii_and_rehydrates_json(self, client) -> None:
        from app.api.deps import set_llm_service

        stub = _StubLLMService()
        set_llm_service(stub)
        try:
            pdf_bytes = TestRedactPdf._build_pdf()
            res = client.post(
                "/v1/extract",
                files={"file": ("expediente.pdf", pdf_bytes, "application/pdf")},
                data={
                    "template": "nota_simple",
                    "output_format": "json",
                    "language": "es",
                    "burn_after_reading": "true",
                },
                headers={
                    **AUTH_HEADERS,
                    "X-LLM-Provider": "anthropic",
                    "X-LLM-Model": "claude-haiku-5-5",
                    "X-LLM-API-Key": "sk-ant-byok-secret",
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert body["source_type"] == "pdf"
            assert body["template"] == "nota_simple"
            assert body["provider"] == "anthropic"
            assert body["model"] == "claude-haiku-5-5"
            assert body["session_status"] == "burned"
            assert len(body["pages"]) == 2
            assert stub.last_headers["api_key"] == "sk-ant-byok-secret"

            # Verificar recibo de auditoría sin PII
            audit = body["audit"]
            assert audit["audit_id"].startswith("aud_")
            assert len(audit["document_sha256"]) == 64
            assert audit["zero_pii_sent"] is True
            assert audit["vault_status"] == "burned"
            assert audit["burned_at"] is not None
            assert audit["timings_ms"]["total_ms"] >= 0

            # GET /v1/audit registra el recibo sin ningún dato personal ni clave LLM
            audit_list = client.get("/v1/audit", headers=AUTH_HEADERS).json()
            assert audit_list["count"] >= 1
            serialized_audits = str(audit_list)
            assert "12345678Z" not in serialized_audits
            assert "sk-ant-byok-secret" not in serialized_audits

            # El LLM jamás vio los datos reales
            sent_payload = "\n".join(m["content"] for m in stub.calls[0])
            for secret in ("12345678Z", "ES47 2100 0413 1800 0218 0002", "juan.perez@example.com"):
                assert secret not in sent_payload
            assert "[DNI_1]" in sent_payload

            # El JSON devuelto viene rehidratado y parseado
            assert body["extracted_data"]["dni"] == "12345678Z"
            assert body["extracted_data"]["iban"] == "ES47 2100 0413 1800 0218 0002"
            assert body["extracted_data"]["email"] == "juan.perez@example.com"
            assert body["tokens_replaced"] == 3

            # Sesión destruida tras burn_after_reading=true
            assert (
                client.post(
                    "/v1/rehydrate",
                    json={"session_id": body["session_id"], "text": "[DNI_1]"},
                    headers=AUTH_HEADERS,
                ).status_code
                == 404
            )
        finally:
            set_llm_service(None)

    def test_extract_image_ocr_and_rehydrate(self, client) -> None:
        from app.api.deps import set_llm_service, set_ocr_service

        stub = _StubLLMService()
        set_llm_service(stub)
        set_ocr_service(_StubOCRService())
        try:
            res = client.post(
                "/v1/extract",
                files={"file": ("factura.jpg", b"\xff\xd8\xff\xe0fake", "image/jpeg")},
                data={"output_format": "json", "language": "es"},
                headers=AUTH_HEADERS,
            )
            assert res.status_code == 200
            body = res.json()
            assert body["source_type"] == "image"
            assert body["ocr_engine"] == "stub-ocr"
            assert body["extracted_data"]["dni"] == "12345678Z"
            assert "12345678Z" not in "\n".join(m["content"] for m in stub.calls[0])
        finally:
            set_llm_service(None)
            set_ocr_service(None)

    def test_extract_returns_503_when_llm_not_configured(self, client) -> None:
        from app.api.deps import set_llm_service

        set_llm_service(None)
        pdf_bytes = TestRedactPdf._build_pdf()
        res = client.post(
            "/v1/extract",
            files={"file": ("expediente.pdf", pdf_bytes, "application/pdf")},
            headers=AUTH_HEADERS,
        )
        assert res.status_code == 503

    def test_ssrf_guard_in_prod(self) -> None:
        from app.services.llm_service import LLMConfigError, validate_llm_base_url

        assert (
            validate_llm_base_url("https://api.anthropic.com/v1/", "prod")
            == "https://api.anthropic.com/v1"
        )
        with pytest.raises(LLMConfigError):
            validate_llm_base_url("http://api.openai.com/v1", "prod")
        with pytest.raises(LLMConfigError):
            validate_llm_base_url("https://169.254.169.254/latest/meta-data", "prod")
        with pytest.raises(LLMConfigError):
            validate_llm_base_url("https://localhost:11434/v1", "prod")
        with pytest.raises(LLMConfigError):
            validate_llm_base_url("https://10.0.0.5/v1", "prod")

    def test_anthropic_messages_adapter(self, settings) -> None:
        import asyncio

        from app.services.llm_service import LLMService

        captured = {}
        svc = LLMService(settings)

        async def fake_post(endpoint, headers, payload, base_url):
            captured["endpoint"] = endpoint
            captured["headers"] = headers
            captured["payload"] = payload
            return {
                "model": "claude-haiku-5-5",
                "content": [{"type": "text", "text": "DNI: [DNI_1]"}],
                "usage": {"input_tokens": 10, "output_tokens": 5},
            }

        svc._post_json = fake_post  # type: ignore[method-assign]
        res = asyncio.run(
            svc.complete(
                messages=[
                    {"role": "system", "content": "Sistema"},
                    {"role": "user", "content": "Doc [DNI_1]"},
                    {"role": "user", "content": "Extrae DNI"},
                ],
                model="claude-haiku-5-5",
                api_key="sk-ant-test",
            )
        )
        assert captured["endpoint"] == "https://api.anthropic.com/v1/messages"
        assert captured["headers"]["x-api-key"] == "sk-ant-test"
        assert captured["headers"]["anthropic-version"] == "2023-06-01"
        assert captured["payload"]["system"] == "Sistema"
        assert captured["payload"]["messages"] == [
            {"role": "user", "content": "Doc [DNI_1]\n\nExtrae DNI"}
        ]
        assert res.content == "DNI: [DNI_1]"
        assert res.model == "claude-haiku-5-5"


class TestProductionHardening:
    def test_v1_responses_include_no_store_and_security_headers(self, client) -> None:
        pdf_bytes = TestRedactPdf._build_pdf()
        res = client.post(
            "/v1/redact",
            files={"file": ("nota.pdf", pdf_bytes, "application/pdf")},
            headers=AUTH_HEADERS,
        )
        assert res.status_code == 200
        assert res.headers.get("cache-control") == "no-store, no-cache, must-revalidate"
        assert res.headers.get("pragma") == "no-cache"
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("referrer-policy") == "no-referrer"

    def test_rehydrate_json_endpoint_stateless_and_quote_safe(self, client) -> None:
        res = client.post(
            "/v1/rehydrate/json",
            json={
                "data": {
                    "invoice_id": "INV-42",
                    "amount": 1260.08,
                    "holder": "[PERSON_1]",
                    "address": "[LOC_1]",
                    "iban": "[IBAN_1]",
                },
                "mapping": {
                    "[PERSON_1]": 'Ana "Ejemplo" Ruiz',
                    "[LOC_1]": "Avd. Florida, 125\nVigo",
                    "[IBAN_1]": "ES47 2100 0413 1800 0218 0002",
                },
            },
            headers=AUTH_HEADERS,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["session_status"] == "stateless"
        assert body["tokens_replaced"] == 3
        assert body["data"]["amount"] == 1260.08
        assert body["data"]["holder"] == 'Ana "Ejemplo" Ruiz'
        assert body["data"]["address"] == "Avd. Florida, 125\nVigo"
        assert body["data"]["iban"] == "ES47 2100 0413 1800 0218 0002"

    def test_extract_accepts_json_schema_and_validates_invalid_schema(self, client) -> None:
        from app.api.deps import set_llm_service

        pdf_bytes = TestRedactPdf._build_pdf()
        # 1) Schema inválido -> 422
        bad = client.post(
            "/v1/extract",
            files={"file": ("nota.pdf", pdf_bytes, "application/pdf")},
            data={"json_schema": "{not valid json"},
            headers=AUTH_HEADERS,
        )
        assert bad.status_code == 422

        # 2) Schema válido -> se inyecta en el prompt y devuelve JSON estructurado rehidratado
        stub = _StubLLMService()
        set_llm_service(stub)
        try:
            schema = {
                "type": "object",
                "properties": {
                    "titular_dni": {"type": "string"},
                    "iban": {"type": "string"},
                },
                "required": ["titular_dni", "iban"],
            }
            import json as _json

            ok = client.post(
                "/v1/extract",
                files={"file": ("nota.pdf", pdf_bytes, "application/pdf")},
                data={
                    "json_schema": _json.dumps(schema),
                    "language": "es",
                },
                headers={
                    **AUTH_HEADERS,
                    "X-LLM-Provider": "anthropic",
                    "X-LLM-Model": "claude-haiku-5-5",
                    "X-LLM-API-Key": "sk-ant-test",
                },
            )
            assert ok.status_code == 200
            body = ok.json()
            assert body["output_format"] == "json"
            assert body["extracted_data"]["dni"] == "12345678Z"
            assert body["extracted_data"]["iban"] == "ES47 2100 0413 1800 0218 0002"
            sent_prompt = "\n".join(m["content"] for m in stub.calls[0])
            assert '"titular_dni"' in sent_prompt
            assert '"required"' in sent_prompt
        finally:
            set_llm_service(None)

    def test_validate_production_startup_checks(self) -> None:
        from app.core.config import Settings
        from app.core.redis_client import MemoryRedis, RedisBackend
        from app.main import validate_production_startup

        valid_key = "a" * 64
        fake_redis = RedisBackend(client=MemoryRedis(), kind="fakeredis")
        real_redis = RedisBackend(client=MemoryRedis(), kind="redis")

        # 1) Falta PP_VAULT_ENCRYPTION_KEY
        with pytest.raises(RuntimeError):
            validate_production_startup(
                Settings(
                    environment="prod",
                    vault_encryption_key="",
                    api_keys="pp_live_secure_key_123456",
                ),
                real_redis,
            )

        # 2) Clave dev por defecto prohibida en prod
        with pytest.raises(RuntimeError):
            validate_production_startup(
                Settings(
                    environment="prod",
                    vault_encryption_key=valid_key,
                    api_keys="pp-dev-key-0001",
                ),
                real_redis,
            )

        # 3) Redis no real rechazado en prod
        with pytest.raises(RuntimeError):
            validate_production_startup(
                Settings(
                    environment="prod",
                    vault_encryption_key=valid_key,
                    api_keys="pp_live_secure_key_123456",
                    require_real_redis=True,
                ),
                fake_redis,
            )

        # 4) Configuración válida pasa sin error
        validate_production_startup(
            Settings(
                environment="prod",
                vault_encryption_key=valid_key,
                api_keys="pp_live_secure_key_123456",
                require_real_redis=True,
            ),
            real_redis,
        )