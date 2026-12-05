"""Tests de tokenización determinista y rehidratación (motor regex)."""

from __future__ import annotations

from app.services.presidio_service import PresidioService, normalize_entity_value

from .conftest import SAMPLE_TEXT


class TestDeterministicTokenization:
    def test_same_entity_repeated_gets_same_token(self, service: PresidioService) -> None:
        text = (
            "El cliente 12345678Z firmó el contrato. "
            "Contacto alternate: 12345678Z. "
            "Copia adicional para el archivo: 12345678Z."
        )
        result = service.redact(text)
        assert result.redacted_text.count("[DNI_1]") == 3
        assert "[DNI_2]" not in result.redacted_text
        assert result.mapping["[DNI_1]"] == "12345678Z"
        assert result.tokens_used == 1

    def test_different_entities_get_distinct_tokens(self, service: PresidioService) -> None:
        result = service.redact(SAMPLE_TEXT)
        assert "[DNI_1]" in result.redacted_text
        assert "[NIE_1]" in result.redacted_text
        assert "[CIF_1]" in result.redacted_text
        assert "[IBAN_1]" in result.redacted_text
        assert "[CCC_1]" in result.redacted_text
        assert "[EMAIL_1]" in result.redacted_text
        assert "[PHONE_1]" in result.redacted_text
        # Ningún valor original sobrevive en el texto redactado.
        for secret in ("12345678Z", "X1234567L", "A46103834", "juan.perez@example.com", "0200051332"):
            assert secret not in result.redacted_text

    def test_iban_format_variants_share_token(self, service: PresidioService) -> None:
        text = (
            "Paga al IBAN ES47 2100 0413 1800 0218 0002 y confirma en "
            "ES4721000413180002180002."
        )
        result = service.redact(text)
        assert result.tokens_used >= 1
        # Ambas formas normalizan al mismo valor -> un solo token de IBAN.
        iban_tokens = [t for t in result.entities_found if t.startswith("[IBAN_")]
        assert len(iban_tokens) == 1

    def test_invalid_control_digits_are_ignored(self, service: PresidioService) -> None:
        # 12345678A NO es un DNI válido (control debería ser Z) -> no se tokeniza.
        result = service.redact("Referencia falsa: 12345678A y nada más.")
        assert "[DNI_" not in result.redacted_text

    def test_entities_filter(self, service: PresidioService) -> None:
        result = service.redact(SAMPLE_TEXT, entities=["DNI"])
        assert "[DNI_1]" in result.redacted_text
        assert "[IBAN_" not in result.redacted_text
        assert "[EMAIL_" not in result.redacted_text

    def test_rehydrate_restores_original(self, service: PresidioService) -> None:
        result = service.redact(SAMPLE_TEXT)
        # Simular una respuesta de LLM que usa los tokens.
        llm_response = (
            "Resumen: el cliente [DNI_1] (NIE [NIE_1]) de la empresa con CIF "
            "[CIF_1] debe domiciliar la cuota en el IBAN [IBAN_1]. "
            "Confirmado en [EMAIL_1] y tel [PHONE_1]."
        )
        restored, replaced = service.rehydrate(llm_response, result.mapping)
        assert replaced == 6
        assert "12345678Z" in restored
        assert "X1234567L" in restored
        assert "A46103834" in restored
        assert "ES47 2100 0413 1800 0218 0002" in restored
        assert "juan.perez@example.com" in restored
        assert "612345678" in restored
        assert "[DNI_1]" not in restored

    def test_rehydrate_leaves_unknown_tokens(self, service: PresidioService) -> None:
        restored, replaced = service.rehydrate(
            "Hola [PERSON_1] y [DNI_99]", {"[PERSON_1]": "Ana García"}
        )
        assert replaced == 1
        assert "Ana García" in restored
        assert "[DNI_99]" in restored  # token desconocido: se deja intacto

    def test_normalize_entity_value(self) -> None:
        assert normalize_entity_value("EU_IBAN", "es91 2100") == "ES912100"
        assert normalize_entity_value("ES_DNI", "12.345.678-Z") == "12345678Z"
        assert normalize_entity_value("PERSON", "  Juan   PÉREZ ") == "JUAN PÉREZ"
        assert normalize_entity_value("ES_CIF", "a-46.103.834") == "A46103834"

    def test_dotted_dni_and_spanish_legal_names_locations(self, service: PresidioService) -> None:
        text = (
            "Información Registral expedida por:\n"
            "JUAN PEREZ GONZALEZ\n"
            "CALLE MAYOR, 12, 3º\n"
            "28001 - MADRID (MADRID)\n"
            "SOLICITANTE: LOPEZ RUIZ, ANA\n"
            "TITULAR: GARCIA\nMARTINEZ,\nCARLOS con N.I.F. 12.345.678-Z y notario don Luis Castro."
        )
        res = service.redact(text, language="es")
        for secret in (
            "JUAN PEREZ GONZALEZ",
            "LOPEZ RUIZ, ANA",
            "CARLOS",
            "Luis Castro",
            "12.345.678-Z",
            "28001 - MADRID (MADRID)",
        ):
            assert secret not in res.redacted_text
        assert "[DNI_1]" in res.redacted_text
        assert "[PERSON_1]" in res.redacted_text
        assert "[LOC_1]" in res.redacted_text