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
    US_ABA_CONTEXT_BEFORE_RE,
    US_ABA_ROUTING_REGEX,
    US_EIN_REGEX,
    US_ITIN_REGEX,
    US_PHONE_REGEX,
    US_SSN_REGEX,
)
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

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

DNI_SPAN_RE = re.compile(DNI_REGEX)
NIE_SPAN_RE = re.compile(NIE_REGEX)
CIF_SPAN_RE = re.compile(CIF_REGEX)
IBAN_SPAN_RE = re.compile(IBAN_REGEX)
CCC_SPAN_RE = re.compile(CCC_REGEX)
ES_PHONE_RE = re.compile(ES_PHONE_REGEX)
US_SSN_SPAN_RE = re.compile(US_SSN_REGEX)
US_SSN_LABELED_RE = re.compile(
    r"(?i:\bSSN\b|Social\s+Security(?:\s+(?:Number|No\.?|#))?)\s*[:#-]?\s*(\d{9})(?![\d-])"
)
US_ITIN_SPAN_RE = re.compile(US_ITIN_REGEX)
US_EIN_SPAN_RE = re.compile(US_EIN_REGEX)
US_ABA_ROUTING_SPAN_RE = re.compile(US_ABA_ROUTING_REGEX)
US_PHONE_SPAN_RE = re.compile(US_PHONE_REGEX)
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}\d(?!\d)")

# --- Heurística para PERSON y LOCATION en español e inglés (sin spaCy) ---

_NAME_WORD = r"[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑa-záéíóúüñ'-]{1,24}"
_NAME_PART = rf"(?:[A-Z]\.|{_NAME_WORD})"
_NAME_SEQ = rf"{_NAME_WORD}(?:\s+(?:de|del|la|las|los|y)\s+|\s+){_NAME_PART}(?:\s+(?:de|del|la|las|los|y)\s+{_NAME_WORD}|\s+{_NAME_PART}){{0,3}}"

# 1) Nombres tras tratamiento o cargo (ES + EN)
_TITLE_PERSON_RE = re.compile(
    rf"\b(?i:don|doña|d\.|dña\.|sr\.|sra\.|srta\.|mr\.|mrs\.|ms\.|miss|dr\.|prof\.|atty\.)\s+({_NAME_SEQ})"
)

# 2) Nombres tras etiquetas habituales en documentos registrales/fiscales/contratos (ES + EN)
_LABEL_PERSON_RE = re.compile(
    rf"(?i:expedida\s+por|formulada\s+por|solicitante|titular(?:es)?|propietario(?:s)?|"
    rf"comprador(?:es)?|vendedor(?:es)?|arrendador(?:es)?|arrendatario(?:s)?|"
    rf"herederos\s+de|en\s+favor\s+de|otorgada\s+por|"
    rf"taxpayer(?:\s+name)?|name\s+\(as\s+shown[^)\n]*\)|employee(?:\s+name)?|"
    rf"recipient(?:\s+name)?|beneficiary|account\s+holder|patient(?:\s+name)?|"
    rf"client(?:\s+name)?|customer(?:\s+name)?|contractor(?:\s+name)?|"
    rf"landlord|tenant|buyer|seller|borrower|lender|prepared\s+by|signed\s+by|"
    rf"authorized\s+representative|contact(?:\s+person|\s+name)?|attn)\s*:?\s*\n?\s*"
    rf"({_NAME_WORD}(?:[ \t]{{1,3}}{_NAME_PART}){{1,3}}(?:,[ \t]{{0,3}}{_NAME_WORD}(?:[ \t]{{1,3}}{_NAME_PART}){{0,2}})?)"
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

# 5) Nombre completo en línea independiente (cabeceras de facturas, cartas, nóminas)
# Ej.: "José Antonio Fernández Davila" (2-4 palabras en Title Case, sin dígitos ni puntuación societaria)
_TC_WORD = r"[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ'-]{1,22}"
_STANDALONE_PERSON_LINE_RE = re.compile(
    rf"^[ \t]*({_TC_WORD}(?:[ \t]+(?:de|del|la|las|los|y)[ \t]+|[ \t]+){_TC_WORD}(?:[ \t]+(?:de|del|la|las|los|y)[ \t]+{_TC_WORD}|[ \t]+{_TC_WORD}){{0,2}})[ \t]*$",
    flags=re.MULTILINE,
)

# 6) Nombres en MAYÚSCULAS sin coma en cabeceras o celdas de tabla (separadas por 2+ espacios)
# Ej.: "FERNANDEZ DAVILA JOSE ANTONIO" o "1001804F26    PEREZ PORTELA BORJA    SOUTO-GULANS,15,"
_UPPER_NAME_WORD = r"[A-ZÁÉÍÓÚÜÑ]{2,20}"
_UPPER_CELL_PERSON_RE = re.compile(
    rf"(?:^|[ \t]{{2,}})({_UPPER_NAME_WORD}(?:[ \t]{_UPPER_NAME_WORD}){{2,3}})(?=[ \t]{{2,}}|$)",
    flags=re.MULTILINE,
)

_PERSON_STOPWORDS = {
    "CALLE", "AVENIDA", "AVDA", "AVD", "PLAZA", "BARRIO", "CAMINO", "CARRETERA",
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
    # Stopwords societarias y fiscales en español (evita falsos positivos en empresas/etiquetas)
    "SL", "SA", "SLU", "SAU", "SLL", "SC", "CB", "SOCIEDAD", "LIMITADA",
    "ANONIMA", "EMBALAJES", "SERVICIOS", "CONSTRUCCIONES", "INMOBILIARIA",
    "ASESORIA", "CONSULTORIA", "BANCO", "BANCARIA", "CORPORACION", "CAJA",
    "CAIXA", "ABANCA", "BBVA", "SANTANDER", "SABADELL", "BANKINTER",
    "TASACION", "CORRESPONDIENTES", "POBLACION", "DIRECCION", "NUMERO", "PAG",
    "FACTURA", "FRA", "NOMINA", "CONTRATO", "FECHA", "SUMA", "TOTAL", "SUBTOTAL",
    "IVA", "IRPF", "RETENCION", "HONORARIOS", "CONCEPTO", "IMPORTE", "CUOTA",
    "RECIBO", "SALARIOS", "EMPRESA", "TRABAJADOR", "CLIENTE", "EMISOR",
    "PROVEEDOR", "NIF", "CIF", "DNI", "NIE", "IBAN", "CUENTA", "PAGO", "ABONO",
    "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
    "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE",
    # Stopwords corporativas y documentales US/EN
    "LLC", "INC", "CORP", "CORPORATION", "LTD", "COMPANY", "LP", "LLP", "PLLC",
    "SYSTEMS", "TECHNOLOGIES", "SOLUTIONS", "SERVICES", "GROUP", "PARTNERS",
    "HOLDINGS", "ENTERPRISES", "BANK", "NATIONAL", "ASSOCIATION", "INTERNAL",
    "REVENUE", "SERVICE", "DEPARTMENT", "TREASURY", "FORM", "REQUEST",
    "TAXPAYER", "IDENTIFICATION", "NUMBER", "CERTIFICATION", "INVOICE",
    "STATEMENT", "WAGE", "TAX", "FEDERAL", "SOCIAL", "SECURITY", "STREET",
    "AVENUE", "BOULEVARD", "ROAD", "DRIVE", "LANE", "SUITE", "FLOOR",
    "APARTMENT", "BUILDING", "NORTH", "SOUTH", "EAST", "WEST", "STATES",
    "AMERICA", "UNITED",
}

# --- Ubicaciones y domicilios en español e inglés (US) ---

_US_STATE_CODE = (
    r"(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|"
    r"MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|PR|RI|SC|SD|TN|TX|UT|VT|"
    r"VA|WA|WV|WI|WY)"
)
_US_STREET_ADDR_RE = re.compile(
    rf"\b\d{{1,6}}\s+(?:[NSEW]\.?\s+)?[A-Z][A-Za-z0-9.'-]{{1,25}}(?:[ \t]+[A-Z][A-Za-z0-9.'-]{{1,25}}){{0,3}}[ \t]+"
    rf"(?:Street|St\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Road|Rd\.?|Drive|Dr\.?|Lane|Ln\.?|Way|Court|Ct\.?|Place|Pl\.?|Terrace|Ter\.?|Parkway|Pkwy\.?|Highway|Hwy\.?)"
    rf"(?:[ \t]+(?:NW|NE|SW|SE|N|S|E|W))?"
    rf"(?:,\s*(?:Suite|Ste\.?|Apt\.?|Apartment|Unit|Floor|Fl\.?|#)\s*[A-Za-z0-9-]+)?"
    rf"(?:,\s*[A-Z][A-Za-z.'-]+(?:[ \t]+[A-Z][A-Za-z.'-]+){{0,2}},\s*{_US_STATE_CODE}\s+\d{{5}}(?:-\d{{4}})?)?"
)
_US_CITY_STATE_ZIP_RE = re.compile(
    rf"\b[A-Z][A-Za-z.'-]+(?:[ \t]+[A-Z][A-Za-z.'-]+){{0,2}},\s*{_US_STATE_CODE}\s+\d{{5}}(?:-\d{{4}})?\b"
)

# Código postal español válido (01000-52999) + localidad/provincia (con guion, punto, coma o espacio simple,
# sin saltar huecos de columna de 2+ espacios ni tragarse etiquetas como "NIF:").
_ES_CP_WORD = r"[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑa-záéíóúüñ'-]{1,25}"
_POSTAL_CITY_RE = re.compile(
    rf"\b(?:0[1-9]|[1-4]\d|5[0-2])\d{{3}}(?:[ \t]?[-–.,][ \t]?|[ \t])"
    rf"{_ES_CP_WORD}(?:(?:[ \t](?:de|del|da|do|dos|das|la|las|los|e|i|y))?[ \t]{_ES_CP_WORD}|[-–]{_ES_CP_WORD}){{0,4}}"
    rf"(?:[.,][ \t]{_ES_CP_WORD})?"
    rf"(?:[ \t]\([A-ZÁÉÍÓÚÜÑa-záéíóúüñ \t]{{2,30}}\))?"
)
_STREET_ADDR_RE = re.compile(
    r"\b(?:Calle|C/|C\.|Cl\.?|Avda\.?|Avd\.?|Av\.|Avenida|Plaza|Pl\.|Pza\.?|Paseo|Pso\.?|"
    r"Camino|Barrio|Urb\.?|Urbanización|Carretera|Ctra\.?|Ronda|Travesía|Polígono|Pol\.?(?:\s+Ind\.?)?|"
    r"R[úu]a|Carrer|Estrada|Lugar|Lg\.?)[ \t]+"
    r"[A-ZÁÉÍÓÚÜÑ](?:(?!  )[^\n;]){2,55}?(?:,[ \t]*(?:nº|núm\.?|num\.?)?[ \t]*\d+(?:(?!  )[^\n;]){0,18}|[ \t]+\d+[A-Za-zºª]*(?:[ \t]+\d+[ºª][A-Za-z]?)?)",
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

    def analyze_structured(
        self,
        text: str,
        language: str = "es",
        entities: Optional[List[str]] = None,
    ) -> List[PIIMatch]:
        """Solo identificadores estructurados con validación matemática (sin heurística NER)."""
        structured_only = [
            e
            for e in (
                entities
                if entities is not None
                else [
                    "ES_DNI",
                    "ES_NIE",
                    "ES_CIF",
                    "EU_IBAN",
                    "ES_CCC",
                    "ES_PHONE",
                    "US_SSN",
                    "US_ITIN",
                    "US_EIN",
                    "US_ABA_ROUTING",
                    "US_PHONE",
                    "PHONE_NUMBER",
                    "EMAIL",
                    "CREDIT_CARD",
                ]
            )
            if e not in {"PERSON", "LOCATION"}
        ]
        if not structured_only:
            return []
        return self.analyze(text, language=language, entities=structured_only)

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
        if enabled("US_SSN"):
            for m in US_SSN_SPAN_RE.finditer(text):
                if validate_us_ssn(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "US_SSN", 0.99, m.group()))
            for m in US_SSN_LABELED_RE.finditer(text):
                if validate_us_ssn(m.group(1)):
                    hits.append(
                        PIIMatch(m.start(1), m.end(1), "US_SSN", 0.98, m.group(1))
                    )
        if enabled("US_ITIN"):
            for m in US_ITIN_SPAN_RE.finditer(text):
                if validate_us_itin(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "US_ITIN", 0.99, m.group()))
        if enabled("US_EIN"):
            for m in US_EIN_SPAN_RE.finditer(text):
                if validate_us_ein(m.group()):
                    hits.append(PIIMatch(m.start(), m.end(), "US_EIN", 0.96, m.group()))
        if enabled("US_ABA_ROUTING"):
            for m in US_ABA_ROUTING_SPAN_RE.finditer(text):
                prefix = text[max(0, m.start() - 48) : m.start()]
                if US_ABA_CONTEXT_BEFORE_RE.search(prefix) and validate_us_aba_routing(
                    m.group()
                ):
                    hits.append(
                        PIIMatch(m.start(), m.end(), "US_ABA_ROUTING", 0.98, m.group())
                    )
        if enabled("US_PHONE") or enabled("PHONE_NUMBER"):
            target_phone_type = "US_PHONE" if enabled("US_PHONE") else "PHONE_NUMBER"
            for m in US_PHONE_SPAN_RE.finditer(text):
                if validate_us_phone(m.group()):
                    hits.append(
                        PIIMatch(m.start(), m.end(), target_phone_type, 0.88, m.group())
                    )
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
                (_STANDALONE_PERSON_LINE_RE, 0.76),
                (_UPPER_CELL_PERSON_RE, 0.75),
            ):
                for m in pattern.finditer(text):
                    val = m.group(1)
                    if _looks_like_person(val):
                        hits.append(
                            PIIMatch(m.start(1), m.end(1), "PERSON", score, val)
                        )

        if enabled("LOCATION"):
            for m in _US_STREET_ADDR_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "LOCATION", 0.86, m.group()))
            for m in _US_CITY_STATE_ZIP_RE.finditer(text):
                hits.append(PIIMatch(m.start(), m.end(), "LOCATION", 0.85, m.group()))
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
