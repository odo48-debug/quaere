"""Validadores puros de identificadores españoles, europeos y estadounidenses.

Sin dependencias externas (testeables en aislamiento):

- DNI:  8 dígitos + letra (tabla TRWAGMYFPDXBNJZSQVHLCKE, módulo 23).
- NIE:  X/Y/Z + 7 dígitos + letra (prefijo X=0, Y=1, Z=2).
- CIF:  letra jurídica + 7 dígitos + control (dígito o letra JABCDEFGHI).
- IBAN: formato + longitud por país + mod-97 (mover 4 primeros chars al final,
        letras a base 36, módulo 97 == 1).
- US_SSN: 9 dígitos SSA (sin áreas 000, 666 ni 900-999, ni grupos/series en cero).
- US_ITIN: 9 dígitos IRS comenzando por 9 con rango de grupo válido.
- US_EIN: 9 dígitos IRS (XX-XXXXXXX) con prefijo de campus válido.
- US_ABA_ROUTING: 9 dígitos bancarios Fedwire/ACH con prefijo Federal Reserve y checksum ABA mod-10.
- US_PHONE: teléfono NANP de 10 dígitos (+1 opcional, NXX-NXX-XXXX).
"""

from __future__ import annotations

import re
from typing import Optional

DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
NIE_PREFIXES = {"X": 0, "Y": 1, "Z": 2}
CIF_CONTROL_LETTERS = "JABCDEFGHI"
CIF_NUMBER_ONLY = set("ABEH")   # control siempre numérico
CIF_LETTER_ONLY = set("NPQRSW")  # control siempre letra
CIF_FIRST_LETTERS = set("ABCDEFGHJNPQRSUVW")

DNI_RE = re.compile(r"^\d{8}[A-HJ-NP-TV-Z]$")
NIE_RE = re.compile(r"^[XYZ]\d{7}[A-HJ-NP-TV-Z]$")
CIF_RE = re.compile(r"^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$")
IBAN_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")

# Longitudes IBAN oficiales (SEPA/Euro). Países no listados: solo mod-97.
IBAN_LENGTHS = {
    "AD": 12, "AE": 19, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22,
    "BH": 22, "BR": 29, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22,
    "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FO": 18,
    "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GR": 27, "GT": 28, "HR": 21,
    "HU": 28, "IE": 22, "IL": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30,
    "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21,
    "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MR": 27, "MT": 31, "MU": 30,
    "NL": 18, "NO": 15, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29,
    "RO": 24, "RS": 22, "SA": 24, "SC": 31, "SE": 24, "SI": 19, "SK": 24,
    "SM": 27, "ST": 25, "SV": 28, "TL": 23, "TN": 24, "TR": 26, "VG": 24,
    "XK": 20,
}


def _compact_id(value: str) -> str:
    return re.sub(r"[-.\s]", "", value.strip().upper())


def validate_dni(value: str) -> bool:
    """DNI español: 8 dígitos + letra de control (n % 23)."""
    v = _compact_id(value)
    if not DNI_RE.match(v):
        return False
    return v[8] == DNI_LETTERS[int(v[:8]) % 23]


def validate_nie(value: str) -> bool:
    """NIE español: X/Y/Z + 7 dígitos + letra de control."""
    v = _compact_id(value)
    if not NIE_RE.match(v):
        return False
    number = str(NIE_PREFIXES[v[0]]) + v[1:8]
    return v[8] == DNI_LETTERS[int(number) % 23]


def validate_cif(value: str) -> bool:
    """CIF/NIF de persona jurídica española.

    Suma posicional sobre los 7 dígitos (impares x2 con suma de cifras),
    índice de control (10 - suma % 10) % 10 -> dígito o letra JABCDEFGHI.
    """
    v = value.strip().upper().replace("-", "").replace(".", "").replace(" ", "")
    if not CIF_RE.match(v):
        return False
    kind, digits, control = v[0], v[1:8], v[8]
    total = 0
    for position, char in enumerate(digits, start=1):
        n = int(char)
        if position % 2 == 1:  # posiciones impares (1-based)
            n *= 2
            n = n // 10 + n % 10
        total += n
    index = (10 - (total % 10)) % 10
    control_digit = str(index)
    control_letter = CIF_CONTROL_LETTERS[index]
    if kind in CIF_NUMBER_ONLY:
        return control == control_digit
    if kind in CIF_LETTER_ONLY:
        return control == control_letter
    return control == control_digit or control == control_letter


def normalize_iban(value: str) -> str:
    return re.sub(r"[\s-]+", "", value).upper()


def validate_iban(value: str) -> bool:
    """IBAN europeo: formato, longitud por país y verificación mod-97."""
    v = normalize_iban(value)
    if not IBAN_RE.match(v):
        return False
    country = v[:2]
    expected = IBAN_LENGTHS.get(country)
    if expected is not None and len(v) != expected:
        return False
    rearranged = v[4:] + v[:4]
    numeric = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(numeric) % 97 == 1


def validate_spanish_id(value: str) -> bool:
    """Dispatcher: ¿es un DNI, NIE o CIF válido?"""
    return validate_dni(value) or validate_nie(value) or validate_cif(value)


CCC_WEIGHTS = [1, 2, 4, 8, 5, 10, 9, 7, 3, 6]


def _ccc_control(digits10: str) -> int:
    total = sum(int(d) * w for d, w in zip(digits10, CCC_WEIGHTS))
    result = 11 - (total % 11)
    if result == 10:
        return 1
    if result == 11:
        return 0
    return result


def validate_ccc(value: str) -> bool:
    """CCC española: 20 dígitos EEEE OOOO DC CCCCCCCCCC con doble control mod-11."""
    v = re.sub(r"[\s-]", "", value)
    if not re.fullmatch(r"\d{20}", v):
        return False
    return (
        _ccc_control("00" + v[:8]) == int(v[8])
        and _ccc_control(v[10:20]) == int(v[9])
    )


def compute_dni_letter(number: int) -> str:
    return DNI_LETTERS[number % 23]


def expected_cif_control(value: str) -> Optional[tuple]:
    """Devuelve (dígito, letra) de control esperados para un CIF, o None."""
    v = value.strip().upper()
    if not CIF_RE.match(v):
        return None
    digits = v[1:8]
    total = 0
    for position, char in enumerate(digits, start=1):
        n = int(char)
        if position % 2 == 1:
            n *= 2
            n = n // 10 + n % 10
        total += n
    index = (10 - (total % 10)) % 10
    return str(index), CIF_CONTROL_LETTERS[index]


# ---------------------------------------------------------------------------
# Validadores Estados Unidos (SSN, ITIN, EIN, ABA Routing, NANP Phone)
# ---------------------------------------------------------------------------

US_EIN_VALID_PREFIXES = {
    1, 2, 3, 4, 5, 6,
    10, 11, 12, 13, 14, 15, 16,
    20, 21, 22, 23, 24, 25, 26, 27,
    30, 31, 32, 33, 34, 35, 36, 37, 38, 39,
    40, 41, 42, 43, 44, 45, 46, 47, 48,
    50, 51, 52, 53, 54, 55, 56, 57, 58, 59,
    60, 61, 62, 63, 64, 65, 66, 67, 68,
    71, 72, 73, 74, 75, 76, 77,
    80, 81, 82, 83, 84, 85, 86, 87, 88,
    90, 91, 92, 93, 94, 95,
    98, 99,
}


def validate_us_ssn(value: str) -> bool:
    """US Social Security Number (SSA): 9 dígitos sin áreas 000, 666 ni 900-999."""
    v = re.sub(r"[-.\s]", "", value.strip())
    if not re.fullmatch(r"\d{9}", v):
        return False
    area = int(v[:3])
    group = int(v[3:5])
    serial = int(v[5:])
    if area == 0 or area == 666 or area >= 900:
        return False
    if group == 0 or serial == 0:
        return False
    return True


def validate_us_itin(value: str) -> bool:
    """US Individual Taxpayer Identification Number (IRS): 9XX-XX-XXXX con rango oficial."""
    v = re.sub(r"[-.\s]", "", value.strip())
    if not re.fullmatch(r"9\d{8}", v):
        return False
    group = int(v[3:5])
    serial = int(v[5:])
    if serial == 0:
        return False
    valid_group = (
        50 <= group <= 65
        or 70 <= group <= 88
        or 90 <= group <= 92
        or 94 <= group <= 99
    )
    return valid_group


def validate_us_ein(value: str) -> bool:
    """US Employer Identification Number (IRS): XX-XXXXXXX con prefijo de campus válido."""
    v = re.sub(r"[-.\s]", "", value.strip())
    if not re.fullmatch(r"\d{9}", v):
        return False
    prefix = int(v[:2])
    serial = int(v[2:])
    if prefix not in US_EIN_VALID_PREFIXES or serial == 0:
        return False
    return True


def validate_us_aba_routing(value: str) -> bool:
    """US ABA Routing Transit Number: 9 dígitos con prefijo Fed y checksum mod-10 (3,7,1)."""
    v = re.sub(r"[\s-]", "", value.strip())
    if not re.fullmatch(r"\d{9}", v) or v == "000000000":
        return False
    prefix = int(v[:2])
    valid_prefix = (
        (1 <= prefix <= 12)
        or (21 <= prefix <= 32)
        or (61 <= prefix <= 72)
        or prefix == 80
    )
    if not valid_prefix:
        return False
    d = [int(ch) for ch in v]
    checksum = (
        3 * (d[0] + d[3] + d[6])
        + 7 * (d[1] + d[4] + d[7])
        + (d[2] + d[5] + d[8])
    )
    return checksum % 10 == 0


def validate_us_phone(value: str) -> bool:
    """Teléfono estadounidense NANP: 10 dígitos (+1 opcional) con NXX válido."""
    digits = "".join(re.findall(r"\d", value))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return False
    if digits[0] not in "23456789" or digits[3] not in "23456789":
        return False
    if digits[1:3] == "11":  # Excluir códigos de servicio N11 (911, 411, etc.)
        return False
    return True
