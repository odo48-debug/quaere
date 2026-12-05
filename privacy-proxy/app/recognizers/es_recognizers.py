"""Reconocedores personalizados de Presidio (España / Europa).

`ValidatedPatternRecognizer` extiende `PatternRecognizer` y filtra los spans
detectados aplicando el validador de dígito de control correspondiente, de
forma que solo se reportan identificadores real y válidamente formados:

- ES_DNI: DNI español (letra de control TRWAG...)
- ES_NIE: NIE español (X/Y/Z)
- ES_CIF: CIF/NIF de persona jurídica
- EU_IBAN: IBAN europeo (mod-97)
- ES_PHONE: teléfono español (móvil/fijo, con o sin +34)

Si `presidio-analyzer` no está instalado, el módulo se importa igualmente y
`build_custom_recognizers()` devuelve [] (el servicio cae al motor regex).
"""

from __future__ import annotations

import re
from typing import Any, Callable, List, Optional

from .validators import (
    validate_ccc,
    validate_cif,
    validate_dni,
    validate_iban,
    validate_nie,
    validate_us_aba_routing,
    validate_us_ein,
    validate_us_itin,
    validate_us_phone,
    validate_us_ssn,
)

try:  # pragma: no cover - dependiente del entorno
    from presidio_analyzer import Pattern, PatternRecognizer

    PRESIDIO_AVAILABLE = True
except ImportError:  # pragma: no cover
    PRESIDIO_AVAILABLE = False
    Pattern = None  # type: ignore[assignment]
    PatternRecognizer = object  # type: ignore[assignment,misc]

# Patrones con contornos seguros para texto natural (aceptan puntos/guiones en IDs)
DNI_REGEX = r"(?<![\w])(?:\d{8}|\d{1,2}\.\d{3}\.\d{3})[\s\-]?[A-HJ-NP-TV-Z](?![\w])"
NIE_REGEX = r"(?<![\w])[XYZ][\s\-]?(?:\d{7}|\d\.\d{3}\.\d{3})[\s\-]?[A-HJ-NP-TV-Z](?![\w])"
CIF_REGEX = r"(?<![\w])[ABCDEFGHJNPQRSUVW][\s\-]?\d{2}\.?\d{3}\.?\d{2}[\s\-]?[0-9A-J](?![\w])"
IBAN_REGEX = r"(?<![\w])[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){2,7}(?:[ -]?[A-Z0-9]{1,4})?(?![\w])"
CCC_REGEX = r"(?<!\d)\d{4}(?:[\s-]\d{4}[\s-]\d{2}[\s-]\d{10}|\d{4}\d{2}\d{10})(?!\d)"
ES_PHONE_REGEX = r"(?<!\d)(?:(?:\+|00)34[\s.-]?)?[5-9]\d{2}(?:[\s.-]?\d{3}){2}(?!\d)"

# Patrones Estados Unidos (con separadores estándar para no colisionar con teléfonos ES de 9 cifras)
US_SSN_REGEX = r"(?<![\d-])\d{3}(?:-\d{2}-\d{4}|\s\d{2}\s\d{4})(?![\d-])"
US_ITIN_REGEX = r"(?<![\d-])9\d{2}(?:-\d{2}-\d{4}|\s\d{2}\s\d{4})(?![\d-])"
US_EIN_REGEX = r"(?<![\d-])\d{2}-\d{7}(?![\d-])"
US_ABA_ROUTING_REGEX = r"(?<![\d-])\d{9}(?![\d-])"
US_ABA_CONTEXT_BEFORE_RE = re.compile(
    r"(?i:\brouting(?:\s*(?:number|no\.?|#|transit))?|\baba\b|\bach\b|\brtn\b|\btransit(?:\s*(?:number|no\.?|#))?)\s*[:#-]?\s*$"
)
US_PHONE_REGEX = (
    r"(?<![\d-])(?:\+1[\s.-]?)?(?:\([2-9]\d{2}\)[\s.-]?|[2-9]\d{2}[\s.-])[2-9]\d{2}[\s.-]\d{4}(?![\d-])"
)

ES_PHONE_DIGITS_RE = re.compile(r"\d")


def validate_es_phone(value: str) -> bool:
    digits = ES_PHONE_DIGITS_RE.findall(value)
    joined = "".join(digits)
    if joined.startswith("0034"):
        joined = joined[4:]
    elif joined.startswith("34") and len(joined) == 11:
        joined = joined[2:]
    return len(joined) == 9 and joined[0] in "56789"


if PRESIDIO_AVAILABLE:

    class ValidatedPatternRecognizer(PatternRecognizer):  # type: ignore[misc,no-redef]
        """PatternRecognizer que valida el dígito de control del span."""

        def __init__(
            self,
            *,
            entity_type: str,
            name: str,
            regex: str,
            validator: Callable[[str], bool],
            description: str,
            language: str = "es",
            score: float = 0.99,
            context_before_re: Optional[re.Pattern[str]] = None,
        ) -> None:
            patterns = [Pattern(name=f"{entity_type} pattern", regex=regex, score=score)]
            super().__init__(
                supported_entity=entity_type,
                name=name,
                patterns=patterns,
                supported_language=language,
            )
            self._description = description
            self._validator = validator
            self._context_before_re = context_before_re

        def analyze(
            self,
            text: str,
            entities: List[str],
            nlp_artifacts: Any = None,
            regex_flags: Optional[int] = None,
        ):  # type: ignore[no-untyped-def]
            results = super().analyze(
                text=text,
                entities=entities,
                nlp_artifacts=nlp_artifacts,
                regex_flags=regex_flags,
            )
            kept = []
            for result in results:
                if self._context_before_re is not None:
                    prefix = text[max(0, result.start - 48) : result.start]
                    if not self._context_before_re.search(prefix):
                        continue
                value = text[result.start : result.end]
                if self._validator(value):
                    kept.append(result)
            return kept

    def build_custom_recognizers(
        languages: tuple = ("es", "en"),
    ) -> List:
        """Crea los reconocedores personalizados para cada idioma soportado.

        Los identificadores españoles también se registran para `en`: un DNI o
        un IBAN español aparecen igual en textos ingleses.
        """
        recognizers: List = []
        for lang in languages:
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="ES_DNI",
                    name="ES_DNI_Recognizer",
                    regex=DNI_REGEX,
                    validator=validate_dni,
                    description="DNI español con letra de control verificada",
                    language=lang,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="ES_NIE",
                    name="ES_NIE_Recognizer",
                    regex=NIE_REGEX,
                    validator=validate_nie,
                    description="NIE español (X/Y/Z) con letra de control verificada",
                    language=lang,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="ES_CIF",
                    name="ES_CIF_Recognizer",
                    regex=CIF_REGEX,
                    validator=validate_cif,
                    description="CIF español con dígito/letra de control verificada",
                    language=lang,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="EU_IBAN",
                    name="EU_IBAN_Recognizer",
                    regex=IBAN_REGEX,
                    validator=validate_iban,
                    description="IBAN europeo verificado con mod-97",
                    language=lang,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="ES_CCC",
                    name="ES_CCC_Recognizer",
                    regex=CCC_REGEX,
                    validator=validate_ccc,
                    description="CCC bancaria española con doble control mod-11 verificado",
                    language=lang,
                    score=0.97,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="ES_PHONE",
                    name="ES_PHONE_Recognizer",
                    regex=ES_PHONE_REGEX,
                    validator=validate_es_phone,
                    description="Teléfono español (móvil/fijo, opcional +34)",
                    language=lang,
                    score=0.85,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="US_SSN",
                    name="US_SSN_Recognizer",
                    regex=US_SSN_REGEX,
                    validator=validate_us_ssn,
                    description="US Social Security Number (SSA rules verified)",
                    language=lang,
                    score=0.99,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="US_ITIN",
                    name="US_ITIN_Recognizer",
                    regex=US_ITIN_REGEX,
                    validator=validate_us_itin,
                    description="US Individual Taxpayer Identification Number (IRS rules)",
                    language=lang,
                    score=0.99,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="US_EIN",
                    name="US_EIN_Recognizer",
                    regex=US_EIN_REGEX,
                    validator=validate_us_ein,
                    description="US Employer Identification Number (IRS campus prefix)",
                    language=lang,
                    score=0.96,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="US_ABA_ROUTING",
                    name="US_ABA_ROUTING_Recognizer",
                    regex=US_ABA_ROUTING_REGEX,
                    validator=validate_us_aba_routing,
                    description="US ABA Routing Transit Number (mod-10 checksum)",
                    language=lang,
                    score=0.98,
                    context_before_re=US_ABA_CONTEXT_BEFORE_RE,
                )
            )
            recognizers.append(
                ValidatedPatternRecognizer(
                    entity_type="US_PHONE",
                    name="US_PHONE_Recognizer",
                    regex=US_PHONE_REGEX,
                    validator=validate_us_phone,
                    description="US NANP phone number (+1 optional)",
                    language=lang,
                    score=0.88,
                )
            )
        return recognizers

else:  # pragma: no cover

    def build_custom_recognizers(languages: tuple = ("es", "en")) -> List:  # type: ignore(no-redef)
        return []