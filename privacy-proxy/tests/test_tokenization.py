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

    def test_us_w9_and_ach_invoice_tokenization_and_rehydration(
        self, service: PresidioService
    ) -> None:
        us_doc = (
            "Form W-9 — Request for Taxpayer Identification Number\n"
            "Taxpayer Name: Michael R. Carter\n"
            "Business Name: Horizon Cloud Analytics LLC\n"
            "Address: 742 Evergreen Terrace, Suite 200, Austin, TX 78701\n"
            "SSN: 123-45-6789 | Employer EIN: 94-1687665 | Backup ITIN: 912-70-1234\n"
            "ACH Remittance — ABA Routing Number: 021000021\n"
            "Contact: m.carter@horizoncloud.io | Phone: +1 (512) 555-0198 and (512) 555-0198."
        )
        res = service.redact(us_doc, language="en")
        for secret in (
            "Michael R. Carter",
            "742 Evergreen Terrace",
            "Austin, TX 78701",
            "123-45-6789",
            "94-1687665",
            "912-70-1234",
            "021000021",
            "m.carter@horizoncloud.io",
            "555-0198",
        ):
            assert secret not in res.redacted_text

        assert "[PERSON_1]" in res.redacted_text
        assert "[LOC_1]" in res.redacted_text
        assert "[SSN_1]" in res.redacted_text
        assert "[EIN_1]" in res.redacted_text
        assert "[ITIN_1]" in res.redacted_text
        assert "[ROUTING_1]" in res.redacted_text
        assert "[EMAIL_1]" in res.redacted_text
        assert "[PHONE_1]" in res.redacted_text
        # +1 (512) 555-0198 y (512) 555-0198 comparten el mismo token determinista
        assert res.redacted_text.count("[PHONE_1]") == 2
        # El nombre de empresa con LLC no debe confundirse con PERSON
        assert "Horizon Cloud Analytics LLC" in res.redacted_text

        llm_json = (
            '{"taxpayer":"[PERSON_1]","ssn":"[SSN_1]","ein":"[EIN_1]",'
            '"routing":"[ROUTING_1]","phone":"[PHONE_1]","address":"[LOC_1]"}'
        )
        restored, replaced = service.rehydrate(llm_json, res.mapping)
        assert replaced == 6
        assert "Michael R. Carter" in restored
        assert "123-45-6789" in restored
        assert "94-1687665" in restored
        assert "021000021" in restored

    def test_spanish_invoice_standalone_name_and_addresses(
        self, service: PresidioService
    ) -> None:
        invoice = (
            "Carlos Antonio Mendoza Silva\n"
            "Avd. Florida, 125 7ºA\n"
            "36210 - Vigo    NIF: 12345678Z\n\n"
            "Fra 07/26\n"
            "    Fecha: 18-03-2026\n\n"
            "Embalajes Ejemplo, SL\n"
            "A46103834\n"
            "Plaza Constitución, 2 entresuelo\n"
            "03550. San Juan de Alicante. Alicante\n"
            "36450 Salvaterra de Miño-Pontevedra\n\n"
            "Honorarios devengados por los servicios de tasación prestados    300\n"
            "Forma de pago: transferencia CCC ES47 2100-0413-1800-0218-0002\n"
        )
        res = service.redact(invoice, language="es")
        for secret in (
            "Carlos Antonio Mendoza Silva",
            "Avd. Florida, 125 7ºA",
            "36210 - Vigo",
            "12345678Z",
            "A46103834",
            "Plaza Constitución, 2",
            "03550. San Juan de Alicante. Alicante",
            "36450 Salvaterra de Miño-Pontevedra",
            "ES47 2100-0413-1800-0218-0002",
        ):
            assert secret not in res.redacted_text, f"Leaked: {secret} in:\n{res.redacted_text}"

        assert "[PERSON_1]" in res.redacted_text
        assert "[DNI_1]" in res.redacted_text
        assert "[CIF_1]" in res.redacted_text
        assert "[IBAN_1]" in res.redacted_text
        # "NIF:" no debe ser tragado por el código postal anterior
        assert "NIF: [DNI_1]" in res.redacted_text
        # El nombre societario con SL y el concepto no deben enmascararse como PERSON
        assert "Embalajes Ejemplo, SL" in res.redacted_text
        assert "Honorarios devengados" in res.redacted_text

    def test_rehydrate_json_preserves_types_and_escapes_quotes(
        self, service: PresidioService
    ) -> None:
        payload = {
            "invoice_number": "F-2026-01",
            "total": 1260.08,
            "paid": False,
            "notes": None,
            "customer": {
                "name": "[PERSON_1]",
                "address": "[LOC_1]",
                "tags": ["[DNI_1]", "vip"],
            },
        }
        mapping = {
            "[PERSON_1]": 'Ana "La Jefa" Ruiz',
            "[LOC_1]": 'Calle "Mayor", 4\nMadrid',
            "[DNI_1]": "12345678Z",
        }
        restored, count = service.rehydrate_json(payload, mapping)
        assert count == 3
        assert restored["total"] == 1260.08
        assert isinstance(restored["total"], float)
        assert restored["paid"] is False
        assert restored["notes"] is None
        assert restored["customer"]["name"] == 'Ana "La Jefa" Ruiz'
        assert restored["customer"]["address"] == 'Calle "Mayor", 4\nMadrid'
        assert restored["customer"]["tags"] == ["12345678Z", "vip"]

    def test_all_caps_spanish_table_names_and_cl_address(
        self, service: PresidioService
    ) -> None:
        table_doc = (
            "MENDOZA SILVA CARLOS ANTONIO\n"
            "CL Príncipe de Vergara, 43 7ª\n"
            "SOCIEDAD DE TASACION, S.A.\n"
            "DNI/NIF 12345678Z\n"
            "HONORARIOS CORRESPONDIENTES A NOVIEMBRE 2026\n"
            "Descripción    Cliente    Dirección    Población    Honorarios\n"
            "1001804F26    PEREZ PORTELA BORJA    Calle Sol, 15    VIGO    107.00\n"
            "1077869V26    ABANCA CORPORACION BANCARIA SA    Plaza Mayor, 4    LUGO    60.00\n"
            "2049714H26    JUSTE ALONSO JÓNATHAN    Avd. Mar, 8    PONTEVEDRA    157.25\n"
            "3090843U26    BANCO BILBAO VIZCAYA ARGENTARIA SA    CL Sur, 12    MADRID    120.00\n"
            "4037841V26    PARADA PINOS FRANCISCO MIGUEL    Rúa Nova, 3    VIGO    98.00\n"
        )
        res = service.redact(table_doc, language="es")
        for secret in (
            "MENDOZA SILVA CARLOS ANTONIO",
            "CL Príncipe de Vergara, 43 7ª",
            "PEREZ PORTELA BORJA",
            "JUSTE ALONSO JÓNATHAN",
            "PARADA PINOS FRANCISCO MIGUEL",
            "12345678Z",
        ):
            assert secret not in res.redacted_text, f"Leaked: {secret} in:\n{res.redacted_text}"

        # Bancos, sociedades e importes deben conservarse intactos (sin comerse dígitos)
        assert "SOCIEDAD DE TASACION, S.A." in res.redacted_text
        assert "ABANCA CORPORACION BANCARIA SA" in res.redacted_text
        assert "BANCO BILBAO VIZCAYA ARGENTARIA SA" in res.redacted_text
        assert "107.00" in res.redacted_text
        assert "157.25" in res.redacted_text
        assert "120.00" in res.redacted_text
        assert "98.00" in res.redacted_text



