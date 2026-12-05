"""Motor PII de contingencia 100% Python (sin dependencias pesadas).

Se usa cuando Presidio/spaCy no están disponibles (tests ligeros, entornos
minimal). Reutiliza los patrones y validadores de dígito de control y añade
detección heurística en español para PERSON y LOCATION (nombres en actas,
notas simples, contratos, direcciones postales y municipios).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional

from .es_recognizers import (
    CCC_REGEX,
    CIF_REGEX,
    DNI_REGEX,
    ES_PHONE_REGEX,
    IBAN_REGEX,
    NIE_REGEX,
)
from .validators import validate_ccc, validate_cif, validate_dni, validate_iban, validate_nie

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

DNI_SPAN_RE = re.compile(DNI_REGEX)
NIE_SPAN_RE = re.compile(NIE_REGEX)
CIF_SPAN_RE = re.compile(CIF_REGEX)
IBAN_SPAN_RE = re.compile(IBAN_REGEX)
CCC_SPAN_RE = re.compile(CCC_REGEX)
ES_PHONE_RE = re.compile(ES_PHONE_REGEX)
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}\d(?!\d)")

# --- Heurística para PERSON y LOCATION en español (sin spaCy) ---

_NAME_WORD = r"[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑa-záéíóúüñ'-]{1,24}"
_NAME_SEQ = rf"{_NAME_WORD}(?:\s+(?:de|del|la|las|los|y)\s+|\s+){_NAME_WORD}(?:\s+(?:de|del|la|las|los|y)\s+|\s+{_NAME_WORD}){{0,3}}"

# 1) Nombres tras tratamiento o cargo (don / doña / D. / Sr. / Notario...)
_TITLE_PERSON_RE = re.compile(
    rf"\b(?i:don|doña|d\.|dña\.|sr\.|sra\.|srta\.)\s+({_NAME_SEQ})\b"
)

# 2) Nombres tras etiquetas habituales en documentos registrales/contratos
_LABEL_PERSON_RE = re.compile(
    rf"(?i:expedida\s+por|formulada\s+por|solicitante|titular(?:es)?|propietario(?:s)?|"
    rf"comprador(?:es)?|vendedor(?:es)?|arrendador(?:es)?|arrendatario(?:s)?|"
    rf"herederos\s+de|en\s+favor\s+de|otorgada\s+por)\s*:?\s*\n?\s*"
    rf"({_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{1,3}}(?:,[ \t]*{_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{0,2}})?)"
)

# 3) Formato registral "APELLIDO1 APELLIDO2, NOMBRE" (en línea o partido en columnas)
_COMMA_PERSON_RE = re.compile(
    rf"\b([A-ZÁÉÍÓÚÜÑ]{{2,20}}(?:[ \t\n]+[A-ZÁÉÍÓÚÜÑ]{{2,20}}){{0,2}},[ \t\n]*[A-ZÁÉÍÓÚÜÑ]{{2,20}}(?:[ \t\n]+[A-ZÁÉÍÓÚÜÑ]{{2,20}})?)\b"
)

# 4) Colindantes registrales: "Norte, ... Name" / "Sur, ... Name" / "Este, Name"
_BORDER_PERSON_RE = re.compile(
    rf"(?:Norte|Sur|Este|Oeste)(?:\s*,\s*o\s*(?:izquierda|derecha|frente))?\s*,\s*"
    rf"(?:herederos\s+de\s+)?({_NAME_WORD}\s+{_NAME_WORD}(?:\s+{_NAME_WORD})?)\b"
)

_PERSON_STOPWORDS = {
    "CALLE", "AVENIDA", "AVDA", "PLAZA", "BARRIO", "CAMINO", "CARRETERA",
    "FINCA", "REGISTRO", "NOTA", "SIMPLE", "INFORMATIVA", "TOMO", "LIBRO",
    "FOLIO", "ALTA", "FRENTE", "NORTE", "SUR", "ESTE", "OESTE", "DERECHA",
    "IZQUIERDA", "PARROQUIA", "MUNICIPIO", "DESCRIPCION", "CARGAS",
    "OBSERVACIONES", "AVISO", "DERECHOS", "CATEGORIAS", "DESTINATARIOS",
    "FUENTES", "CONDICIONES", "HIPOTECA", "TOTALIDAD", "URBANA", "RUSTICA",
    "SOLICITANTE", "TITULAR", "TITULARIDADES", "ESCRITURA", "PROPIEDAD",
    "INSCRIPCION", "REFERENCIA", "CATASTRO", "IDENTIFICADOR", "SOLICITUD",
    "CODIGO", "REGISTRAL", "UNICO", "SUPERFICIE", "CONSTRUIDA", "TERRENO",
    "DOCUMENTOS", "PENDIENTES", "DESPACHO", "INFORMACION", "BASICA",
    "PROTECCION", "DATOS", "CARACTER", "PERSONAL", "RESPONSABLE", "TRATAMIENTO",
    "FINALIDAD", "BASE", "JURIDICA", "NO", "CONSTA", "ESPANA", "ESPAÑA",
}

# --- Ubicaciones y domicilios en español ---

_POSTAL_CITY_RE = re.compile(
    r"\b\d{5}\s*[-–]\s*[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑa-záéíóúüñ\s]{1,35}(?:\([A-ZÁÉÍÓÚÜÑa-záéíóúüñ\s]{2,30}\))?"
)
_STREET_ADDR_RE = re.compile(
    r"\b(?:Calle|C/|Avda\.?|Avenida|Plaza|Pl\.|Paseo|Camino|Barrio|Urb\.?|Urbanización|Carretera|Ctra\.?|Ronda|Travesía|Polígono)\s+"
    r"[A-ZÁÉÍÓÚÜÑ][^\n;]{2,55}?(?:,\s*(?:nº|núm\.?|num\.?)?\s*\d+[^\n;]{0,16}|\s+\d+[A-Za-zºª]*)",
    flags=re.IGNORECASE,
)
_ADMIN_LOC_RE = re.compile(
    r"\b(?:parroquia|municipio|localidad|término\s+municipal)\s+de\s+([A-ZÁÉÍÓÚÜÑ][a-záéíóúüñA-ZÁÉÍÓÚÜÑ]{2,25}(?:\s+[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]{2,20})?)",
    flags=re.IGNORECASE,
)
_NUMBER_LOC_RE = re.compile(
    r"\b(?:n[úu]mero|n[º°])\s+\d+\s+de\s+([A-ZÁÉÍÓÚÜÑ][a-záéíóúüñA-ZÁÉÍÓÚÜÑ\s]{2,35}?)(?=[,.;\n])",
    flags=re.IGNORECASE,
)
_UPPER_STREET_LINE_RE = re.compile(
    r"^[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ\s]{2,30},\s*\d+(?:,\s*\d+[ºª][^\n]{0,20})?$",
    flags=re.MULTILINE,
)


def _looks_like_person(candidate: str) -> bool:
    tokens = re.findall(r"[A-ZÁÉÍÓÚÜÑa-záéíóúüñ'-]+", candidate)
    if len(tokens) < 2 or len(tokens) > 5:
        return False
    upper_tokens = {t.upper() for t in tokens}
    if upper_tokens & _PERSON_STOPWORDS:
        return False
    return True


@dataclass
class PIIMatch:
    start: int
    end: int
    entity_type: str
    score: float
    value: str


def luhn_ok(number: str) -> bool:
    total = 0
    alternate = False
    for char in reversed(number):
        digit = ord(char) - 48
        if alternate:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
        alternate = not alternate
    return total % 10 == 0


def resolve_overlaps(hits: Iterable[PIIMatch]) -> List[PIIMatch]:
    """Resuelve solapes: empieza antes, gana score, luego span más largo."""
    ordered = sorted(hits, key=lambda h: (h.start, -h.score, -(h.end - h.start)))
    kept: List[PIIMatch] = []
    last_end = -1
    for hit in ordered:
        if hit.start >= last_end:
            kept.append(hit)
            last_end = hit.end
    return kept


class RegexEngine:
    """Detector determinista basado en regex + validadores de control + heurística ES."""

    def analyze(
        self,
        text: str,
        language: str = "es",
        entities: Optional[List[str]] = None,
    ) -> List[PIIMatch]:
        wanted = set(entities) if entities else None

        def enabled(entity_type: str) -> bool:
            return wanted is None or entity_type in wanted

        hits: List[PIIMatch] = []

        if enabled("ES_DNI"):
            for m in DNI_SPAN_RE.finditer(text):
                if validate_dni(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "ES_DNI", 0.99, m.group()))
        if enabled("ES_NIE"):
            for m in NIE_SPAN_RE.finditer(text):
                if validate_nie(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "ES_NIE", 0.99, m.group()))
        if enabled("ES_CIF"):
            for m in CIF_SPAN_RE.finditer(text):
                if validate_cif(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "ES_CIF", 0.99, m.group()))
        if enabled("EU_IBAN"):
            for m in IBAN_SPAN_RE.finditer(text):
                if validate_iban(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "EU_IBAN", 0.99, m.group()))
        if enabled("ES_CCC"):
            for m in CCC_SPAN_RE.finditer(text):
                if validate_ccc(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "ES_CCC", 0.97, m.group()))
        if enabled("ES_PHONE"):
            for m in ES_PHONE_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "ES_PHONE", 0.85, m.group()))
        if enabled("EMAIL"):
            for m in EMAIL_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "EMAIL", 0.95, m.group()))
        if enabled("CREDIT_CARD"):
            for m in CARD_RE.finditer(text):
                compact = re.sub(r"[ -]", "", m.group())
                if 13 <= len(compact) <= 19 and luhn_ok(compact):
                    hits.append(PIIMatch(m.start(), m.end(), "CREDIT_CARD", 0.95, m.group()))

        if enabled("PERSON"):
            for pattern, score in (
                (_TITLE_PERSON_RE, 0.82),
                (_LABEL_PERSON_RE, 0.84),
                (_COMMA_PERSON_RE, 0.83),
                (_BORDER_PERSON_RE, 0.80),
            ):
                for m in pattern.finditer(text):
                    val = m.group(1)
                    if _looks_like_person(val):
                        hits.append(
                            PIIMatch(m.start(1), m.end(1), "PERSON", score, val)
                        )

        if enabled("LOCATION"):
            for m in _POSTAL_CITY_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "LOCATION", 0.85, m.group()))
            for m in _STREET_ADDR_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "LOCATION", 0.82, m.group()))
            for m in _UPPER_STREET_LINE_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "LOCATION", 0.80, m.group()))
            for pattern in (_ADMIN_LOC_RE, _NUMBER_LOC_RE):
                for m in pattern.finditer(text):
                    hits.append(
                        PIIMatch(m.start(1), m.end(1), "LOCATION", 0.78, m.group(1))
                    )

        return resolve_overlaps(hits)
