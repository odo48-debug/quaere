"""Tests unitarios de los validadores con dígito de control."""

from __future__ import annotations

import pytest

from app.recognizers.validators import (
    compute_dni_letter,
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


class TestDni:
    @pytest.mark.parametrize(
        "dni",
        [
            "12345678Z",  # 12345678 % 23 = 14 -> Z
            "00000000T",  # 0 % 23 = 0 -> T
            "53738690H",
            "12345678z",  # minúsculas aceptadas
        ],
    )
    def test_valid(self, dni: str) -> None:
        assert validate_dni(dni)

    @pytest.mark.parametrize(
        "dni",
        [
            "12345678A",  # letra incorrecta
            "1234567Z",  # 7 dígitos
            "123456789A",  # 9 dígitos
            "12345678ñ",  # letra fuera del abecedario DNI
            "abc",
        ],
    )
    def test_invalid(self, dni: str) -> None:
        assert not validate_dni(dni)

    def test_letter_table(self) -> None:
        assert compute_dni_letter(14) == "Z"
        assert compute_dni_letter(0) == "T"


class TestNie:
    @pytest.mark.parametrize(
        "nie",
        [
            "X1234567L",  # 01234567 % 23 = 19 -> L
            "Y1234567X",  # 11234567 % 23 = 10 -> X
            "Z1234567R",  # 21234567 % 23 = 7 -> R
            "x1234567l",
        ],
    )
    def test_valid(self, nie: str) -> None:
        assert validate_nie(nie)

    @pytest.mark.parametrize(
        "nie",
        [
            "X1234567Z",  # letra incorrecta
            "W1234567L",  # prefijo inválido
            "X1234567",  # sin letra
        ],
    )
    def test_invalid(self, nie: str) -> None:
        assert not validate_nie(nie)


class TestCif:
    @pytest.mark.parametrize(
        "cif",
        [
            "A46103834",  # ejemplo canónico (control numérico 4)
            "B12345674",  # B => control numérico (4)
            "A28117315",  # A => control numérico (5)
            "P1234567D",  # P => control letra (D)
            "a-46.103.834",  # formato con separadores
        ],
    )
    def test_valid(self, cif: str) -> None:
        assert validate_cif(cif)

    @pytest.mark.parametrize(
        "cif",
        [
            "A46103835",  # control incorrecto (debería ser 4)
            "B1234567D",  # B exige control numérico, no letra
            "A4610383",  # 6 dígitos
            "K46103834",  # letra jurídica inválida
            "12345678A",
        ],
    )
    def test_invalid(self, cif: str) -> None:
        assert not validate_cif(cif)


class TestIban:
    @pytest.mark.parametrize(
        "iban",
        [
            "ES47 2100 0413 1800 0218 0002",  # con espacios
            "ES47 2100-0413-1800-0218-0002",  # mixto espacio y guiones
            "ES4721000413180002180002",  # compacto
            "GB29NWBK60161331926819",
            "DE89370400440532013000",
        ],
    )
    def test_valid(self, iban: str) -> None:
        assert validate_iban(iban)

    @pytest.mark.parametrize(
        "iban",
        [
            "ES4721000413180002180003",  # mod-97 falla
            "ES91 2100 0413 1800 0002 1800",  # longitud incorrecta
            "FR12345678901234567890123",  # mod-97 falla
            "1S9121000413180002180002",
        ],
    )
    def test_invalid(self, iban: str) -> None:
        assert not validate_iban(iban)


class TestCcc:
    @pytest.mark.parametrize(
        "ccc",
        [
            "2100 0418 45 0200051332",  # con espacios
            "21000418450200051332",  # compacta
            "2100-0418-45-0200051332",  # con guiones
        ],
    )
    def test_valid(self, ccc: str) -> None:
        assert validate_ccc(ccc)

    @pytest.mark.parametrize(
        "ccc",
        [
            "2100 0418 45 0200051333",  # último dígito de cuenta mutado (mod-11 falla)
            "2100 0418 44 0200051332",  # control 1 incorrecto (debería ser 4)
            "2100041845020005133",  # 19 dígitos
            "210004184502000513320",  # 21 dígitos
        ],
    )
    def test_invalid(self, ccc: str) -> None:
        assert not validate_ccc(ccc)


class TestUsSsn:
    @pytest.mark.parametrize(
        "ssn",
        [
            "123-45-6789",
            "123 45 6789",
            "078-05-1120",
            "456789123",
        ],
    )
    def test_valid(self, ssn: str) -> None:
        assert validate_us_ssn(ssn)

    @pytest.mark.parametrize(
        "ssn",
        [
            "000-45-6789",  # área 000 inválida
            "666-45-6789",  # área 666 excluida por SSA
            "900-45-6789",  # rango 900+ reservado a ITIN
            "123-00-6789",  # grupo 00 inválido
            "123-45-0000",  # serie 0000 inválida
            "12345678",     # 8 dígitos
        ],
    )
    def test_invalid(self, ssn: str) -> None:
        assert not validate_us_ssn(ssn)


class TestUsItin:
    @pytest.mark.parametrize(
        "itin",
        [
            "912-70-1234",
            "945-55-9876",
            "987 94 4321",
        ],
    )
    def test_valid(self, itin: str) -> None:
        assert validate_us_itin(itin)

    @pytest.mark.parametrize(
        "itin",
        [
            "123-70-1234",  # no empieza por 9
            "912-40-1234",  # grupo 40 fuera de rangos ITIN IRS
            "912-70-0000",  # serie 0000 inválida
        ],
    )
    def test_invalid(self, itin: str) -> None:
        assert not validate_us_itin(itin)


class TestUsEin:
    @pytest.mark.parametrize(
        "ein",
        [
            "12-3456789",
            "94-1687665",
            "26-0095931",
        ],
    )
    def test_valid(self, ein: str) -> None:
        assert validate_us_ein(ein)

    @pytest.mark.parametrize(
        "ein",
        [
            "00-3456789",  # prefijo 00 inválido
            "07-3456789",  # prefijo 07 no asignado por IRS
            "79-3456789",  # prefijo 79 no asignado por IRS
            "12-0000000",  # serie en ceros
        ],
    )
    def test_invalid(self, ein: str) -> None:
        assert not validate_us_ein(ein)


class TestUsAbaRouting:
    @pytest.mark.parametrize(
        "routing",
        [
            "021000021",  # JPMorgan Chase (checksum 30 % 10 == 0)
            "026009593",  # Bank of America (checksum 110 % 10 == 0)
            "121000248",  # Wells Fargo (checksum 60 % 10 == 0)
            "021000089",  # Citibank
        ],
    )
    def test_valid(self, routing: str) -> None:
        assert validate_us_aba_routing(routing)

    @pytest.mark.parametrize(
        "routing",
        [
            "021000022",  # falla checksum mod-10
            "000000000",  # todo ceros
            "551000027",  # prefijo 55 fuera de rangos Federal Reserve
            "02100002",   # 8 dígitos
        ],
    )
    def test_invalid(self, routing: str) -> None:
        assert not validate_us_aba_routing(routing)


class TestUsPhone:
    @pytest.mark.parametrize(
        "phone",
        [
            "(415) 555-0198",
            "+1 (415) 555-0198",
            "415-555-0198",
            "212.555.0147",
            "+1-512-555-0133",
        ],
    )
    def test_valid(self, phone: str) -> None:
        assert validate_us_phone(phone)

    @pytest.mark.parametrize(
        "phone",
        [
            "(115) 555-0198",  # área empieza por 1
            "(911) 555-0198",  # N11 reservado
            "(415) 155-0198",  # central empieza por 1
            "612345678",       # teléfono español de 9 cifras
        ],
    )
    def test_invalid(self, phone: str) -> None:
        assert not validate_us_phone(phone)
