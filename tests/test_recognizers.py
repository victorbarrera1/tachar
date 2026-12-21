import random

import pytest

from tachar import checksums as c
from tachar.recognizers import KINDS, detect

TEXT = (
    "Hola, soy Ana. Mi RUT es 12.345.678-5 y mi correo ana.perez@gmail.com. "
    "Fono +56 9 8765 4321. CPF 123.456.789-09, CNPJ 12.ABC.345/01DE-35, "
    "CUIT 20-12345678-6. Tarjeta 4111 1111 1111 1111. DNI 30123456. "
    "RUC 20100047218, NIT 900.123.456-8, CLABE 032180000118359719, "
    "CBU 2850590940090418135201."
)


def kinds(text, **kw):
    return [(f.kind, f.text) for f in detect(text, **kw)]


def test_finds_every_kind_in_a_mixed_message():
    found = dict((t, k) for k, t in kinds(TEXT))
    assert found["12.345.678-5"] == "CL_RUT"
    assert found["ana.perez@gmail.com"] == "EMAIL"
    assert found["+56 9 8765 4321"] == "PHONE"
    assert found["123.456.789-09"] == "BR_CPF"
    assert found["12.ABC.345/01DE-35"] == "BR_CNPJ"
    assert found["20-12345678-6"] == "AR_CUIT"
    assert found["4111 1111 1111 1111"] == "CARD"
    assert found["30123456"] == "AR_DNI"
    assert found["20100047218"] == "PE_RUC"
    assert found["900.123.456-8"] == "CO_NIT"
    assert found["032180000118359719"] == "MX_CLABE"
    assert found["2850590940090418135201"] == "AR_CBU"


@pytest.mark.parametrize(
    "text",
    [
        "Pedido N° 1234567890123 por $45.990 el 12.05.2026",
        "Versión 12.345.678-4 del firmware",  # bad check digit
        "Llamar a las 9 1234 5678 horas",  # no phone keyword
        "El código postal es 8320000 y la casa 1234",
        "Total: 1.234.567 CLP",
        "ID de seguimiento 123.456.789-00",  # CPF-shaped, wrong check digits
    ],
)
def test_ignores_lookalikes(text):
    assert kinds(text) == []


def test_keyword_needed_for_bare_rut():
    assert kinds("123456785") == []
    assert kinds("RUT: 123456785") == [("CL_RUT", "123456785")]


def test_curp_and_rfc():
    rng = random.Random(1)
    curp = c.gen_mx_curp(rng)
    rfc = c.gen_mx_rfc(rng)
    assert kinds(f"CURP {curp} y RFC {rfc}") == [("MX_CURP", curp), ("MX_RFC", rfc)]


def test_alphanumeric_cnpj_needs_context_when_bare():
    assert kinds("12ABC34501DE35") == []
    assert kinds("CNPJ 12ABC34501DE35") == [("BR_CNPJ", "12ABC34501DE35")]


def test_country_filter():
    assert all(k in ("CL_RUT", "EMAIL", "PHONE", "CARD") for k, _ in kinds(TEXT, countries=["CL"]))


def test_kind_filter():
    assert kinds(TEXT, kinds=["email"]) == [("EMAIL", "ana.perez@gmail.com")]


def test_sentence_end_period_is_not_part_of_value():
    assert kinds("Mi RUT es 12.345.678-5.") == [("CL_RUT", "12.345.678-5")]


def test_brazilian_phone():
    assert kinds("Me liga no (11) 98765-4321") == [("PHONE", "(11) 98765-4321")]


def test_kinds_listed():
    assert "CL_RUT" in KINDS and "BR_CPF" in KINDS and "EMAIL" in KINDS


def test_random_generated_values_are_found_with_keyword():
    rng = random.Random(42)
    labels = {
        "CL_RUT": "RUT",
        "BR_CPF": "CPF",
        "BR_CNPJ": "CNPJ",
        "MX_CURP": "CURP",
        "MX_CLABE": "CLABE",
        "AR_CUIT": "CUIT",
        "AR_CBU": "CBU",
        "PE_RUC": "RUC",
        "CARD": "tarjeta",
    }
    for kind, label in labels.items():
        for _ in range(50):
            value = c.GENERATORS[kind](rng)
            got = kinds(f"Mi {label} es {value}, gracias")
            assert got == [(kind, value)], (kind, value, got)


@pytest.mark.parametrize(
    "text",
    [
        "fecha +1980-02-29 01:00",  # date after a plus sign
        "valor +1.12345679",  # float
        "IMSI 460001234567890",  # Luhn-valid but no card issuer uses 15 digits after a 4
        "timestamp 946706400000000000",  # 18 digits, no Mexican bank code
        "Y-tunnus 2077474-0",  # Finnish business ID, not a Uruguayan cédula without a keyword
    ],
)
def test_real_world_false_positives_stay_out(text):
    assert kinds(text) == []


def test_uruguay_ci_without_dots_needs_keyword():
    assert kinds("CI 1234567-2") == [("UY_CI", "1234567-2")]
