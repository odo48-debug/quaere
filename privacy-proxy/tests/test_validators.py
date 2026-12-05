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