"""Tests unitarios del motor NER ONNX (Piiranha-v1 INT8) y su integración híbrida."""

from __future__ import annotations

from app.services.onnx_pii_service import (
    NerSpan,
    chunk_text_preserving_lines,
    merge_ner_spans,
)
from app.services.presidio_service import PresidioService


class _StubOnnxEngine:
    model_name = "piiranha-v1-int8"

    def analyze(self, text: str, entities=None):
        hits = []
        for needle, etype in (
            ("Carlos Antonio Mendoza", "PERSON"),
            ("Avd. Florida, 125 7ºA", "LOCATION"),
        ):
            idx = text.find(needle)
            if idx != -1:
                hits.append(NerSpan(idx, idx + len(needle), etype, 0.94))
        return hits


class TestOnnxPiiHelpers:
    def test_chunk_text_preserves_offsets_and_line_boundaries(self) -> None:
        text = "\n".join(f"Línea {i}: contenido de ejemplo {i}" for i in range(40))
        chunks = chunk_text_preserving_lines(text, max_chars=200)
        assert len(chunks) > 1
        reconstructed = "".join(fragment for _, fragment in chunks)
        assert reconstructed == text
        for offset, fragment in chunks:
            assert text[offset : offset + len(fragment)] == fragment

    def test_merge_ner_spans_combines_adjacent_same_line_without_crossing_columns(self) -> None:
        text = "José Antonio Fernández Davila    Avd. Florida, 125 7ºA\nPEREZ PORTELA BORJA"
        raw = [
            NerSpan(0, 12, "PERSON", 0.91),   # José Antonio
            NerSpan(13, 29, "PERSON", 0.95),  # Fernández Davila
            NerSpan(33, 45, "LOCATION", 0.88),  # Avd. Florida
            NerSpan(47, 54, "LOCATION", 0.90),  # 125 7ºA
            NerSpan(55, 68, "PERSON", 0.89),  # PEREZ PORTELA (línea siguiente)
            NerSpan(69, 74, "PERSON", 0.92),  # BORJA
        ]
        merged = merge_ner_spans(text, raw)
        assert [(text[s.start : s.end], s.entity_type) for s in merged] == [
            ("José Antonio Fernández Davila", "PERSON"),
            ("Avd. Florida, 125 7ºA", "LOCATION"),
            ("PEREZ PORTELA BORJA", "PERSON"),
        ]

    def test_onnx_piiranha_combines_with_structured_validators_without_regex_noise(
        self, settings
    ) -> None:
        svc = PresidioService(
            settings,
            engine_kind="onnx-piiranha",
            onnx_engine=_StubOnnxEngine(),
            loaded_models=["piiranha-v1-int8"],
        )
        doc = (
            "Carlos Antonio Mendoza\n"
            "Avd. Florida, 125 7ºA\n"
            "NIF: 12345678Z\n"
            "IBAN: ES47 2100-0413-1800-0218-0002\n"
            "SUMA 300 €\n"
        )
        res = svc.redact(doc, language="es")
        assert "[PERSON_1]" in res.redacted_text
        assert "[LOC_1]" in res.redacted_text
        assert "[DNI_1]" in res.redacted_text
        assert "[IBAN_1]" in res.redacted_text
        assert "SUMA 300 €" in res.redacted_text
        assert res.mapping["[PERSON_1]"] == "Carlos Antonio Mendoza"
        assert res.mapping["[LOC_1]"] == "Avd. Florida, 125 7ºA"
        assert res.mapping["[DNI_1]"] == "12345678Z"
        assert res.mapping["[IBAN_1]"] == "ES47 2100-0413-1800-0218-0002"
