import random

import pytest

from tachar import checksums as c

stdnum = pytest.importorskip("stdnum")
from stdnum.ar import cbu, cuit  # noqa: E402
from stdnum.br import cnpj, cpf  # noqa: E402
from stdnum.cl import rut  # noqa: E402
from stdnum.co import nit  # noqa: E402
from stdnum.mx import curp, rfc  # noqa: E402
from stdnum.pe import ruc  # noqa: E402

REFERENCE = {
    "CL_RUT": (c.cl_rut_ok, rut.is_valid),
    "BR_CPF": (c.br_cpf_ok, cpf.is_valid),
    "BR_CNPJ": (c.br_cnpj_ok, cnpj.is_valid),
    "MX_CURP": (c.mx_curp_ok, curp.is_valid),
    "AR_CUIT": (c.ar_cuit_ok, cuit.is_valid),
    "AR_CBU": (c.ar_cbu_ok, cbu.is_valid),
    "CO_NIT": (c.co_nit_ok, nit.is_valid),
    "PE_RUC": (c.pe_ruc_ok, ruc.is_valid),
}


@pytest.mark.parametrize("kind", sorted(REFERENCE))
def test_generated_values_pass_ours_and_stdnum(kind):
    ours, ref = REFERENCE[kind]
    rng = random.Random(kind)
    for _ in range(300):
        value = c.GENERATORS[kind](rng)
        assert ours(value), value
        assert ref(value), value


@pytest.mark.parametrize("kind", sorted(REFERENCE))
def test_agrees_with_stdnum_on_mutations(kind):
    ours, ref = REFERENCE[kind]
    rng = random.Random("m" + kind)
    for _ in range(300):
        value = list(c.GENERATORS[kind](rng))
        i = rng.randrange(len(value))
        if value[i].isdigit():
            value[i] = str((int(value[i]) + rng.randint(1, 9)) % 10)
        mutated = "".join(value)
        assert ours(mutated) == bool(ref(mutated)), mutated


def test_rfc_strict_matches_stdnum_check_digits():
    rng = random.Random(7)
    for _ in range(200):
        value = c.gen_mx_rfc(rng)
        assert c.mx_rfc_ok(value, strict=True)
        assert rfc.is_valid(value, validate_check_digits=True), value


@pytest.mark.parametrize(
    "value,ok",
    [
        ("123456785", True),  # Chile, from SII examples
        ("11111111K", False),
        ("111111111", True),
        ("60803000K", True),  # SII
        ("12ABC34501DE35", True),  # alphanumeric CNPJ example from Receita Federal
        ("11444777000161", True),
        ("11111111111111", False),
    ],
)
def test_known_values(value, ok):
    fn = c.cl_rut_ok if len(value) <= 9 else c.br_cnpj_ok
    assert fn(value) is ok


def test_uruguay_ci():
    assert c.uy_ci_ok("12345672")
    assert not c.uy_ci_ok("12345671")
    rng = random.Random(3)
    for _ in range(100):
        assert c.uy_ci_ok(c.gen_uy_ci(rng))


def test_luhn():
    assert c.luhn_ok("4111111111111111")
    assert not c.luhn_ok("4111111111111112")
    assert not c.luhn_ok("41111")


def test_compact():
    assert c.compact("12.345.678-5") == "123456785"
    assert c.compact("12.abc.345/01de-35") == "12ABC34501DE35"


def test_clabe_banxico_example():
    # Example account published by Banco de México
    assert c.mx_clabe_ok("032180000118359719")
    assert not c.mx_clabe_ok("032180000118359718")
