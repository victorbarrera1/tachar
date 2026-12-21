"""Check-digit validators and generators for Latin American identifiers.

Every function here works on a *compact* value: digits and letters only,
upper case, no dots, dashes or spaces. Use :func:`compact` first.

The algorithms follow the public specifications of each issuing authority
and are cross-checked against python-stdnum in the test suite.
"""

from __future__ import annotations

import random
import re
from datetime import date

__all__ = [
    "compact",
    "luhn_ok",
    "cl_rut_dv",
    "cl_rut_ok",
    "br_cpf_ok",
    "br_cnpj_ok",
    "mx_curp_ok",
    "mx_rfc_ok",
    "mx_clabe_ok",
    "ar_cuit_ok",
    "ar_cbu_ok",
    "co_nit_ok",
    "pe_ruc_ok",
    "uy_ci_ok",
    "GENERATORS",
]

_COMPACT_RE = re.compile(r"[\s.\-/]")


def compact(value: str) -> str:
    """Strip separators and upper-case a value."""
    return _COMPACT_RE.sub("", value).upper()


def _digits(value: str) -> list[int]:
    return [int(c) for c in value]


def _all_same(value: str) -> bool:
    return len(set(value)) == 1


# --------------------------------------------------------------- generic


def luhn_ok(number: str) -> bool:
    """Luhn mod-10, used by payment cards."""
    if not number.isdigit() or len(number) < 12:
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_CARD_RULES = (
    # (prefixes, allowed lengths)
    (("34", "37"), (15,)),  # American Express
    (("36", "38", "300", "301", "302", "303", "304", "305"), (14, 16, 17, 18, 19)),  # Diners
    (("35",), (16, 17, 18, 19)),  # JCB
    (("4",), (13, 16, 19)),  # Visa
    (tuple(str(n) for n in range(51, 56)), (16,)),  # Mastercard
    (tuple(str(n) for n in range(2221, 2721)), (16,)),  # Mastercard 2-series
    (("6011", "65", "644", "645", "646", "647", "648", "649"), (16, 17, 18, 19)),  # Discover
    (("62",), (16, 17, 18, 19)),  # UnionPay
    (
        (
            "5067",
            "509",
            "6362",
            "6363",
            "4011",
            "4312",
            "4389",
            "4514",
            "4576",
            "6504",
            "6505",
            "6516",
            "6550",
        ),
        (16,),
    ),  # Elo
    (("606282", "3841"), (13, 16, 19)),  # Hipercard
)


def card_ok(number: str) -> bool:
    """Luhn plus a known issuer prefix and a length that issuer uses."""
    if not luhn_ok(number):
        return False
    for prefixes, lengths in _CARD_RULES:
        if len(number) in lengths and number.startswith(prefixes):
            return True
    return False


def _luhn_digit(partial: str) -> str:
    for d in "0123456789":
        if luhn_ok(partial + d):
            return d
    raise AssertionError("unreachable")


# ----------------------------------------------------------------- Chile


def cl_rut_dv(body: str) -> str:
    """Return the RUT/RUN check digit (0-9 or K) for the numeric body."""
    total = 0
    for i, d in enumerate(reversed(body)):
        total += int(d) * (2 + i % 6)
    r = 11 - total % 11
    return {11: "0", 10: "K"}.get(r, str(r))


def cl_rut_ok(value: str) -> bool:
    """Chilean RUT/RUN, e.g. ``123456785`` (body + check digit)."""
    if len(value) < 8 or len(value) > 9:
        return False
    body, dv = value[:-1], value[-1]
    if not body.isdigit() or body.startswith("0"):
        return False
    return cl_rut_dv(body) == dv


# ---------------------------------------------------------------- Brazil


def _cpf_digits(nine: str) -> str:
    d = _digits(nine)
    d1 = sum(v * (10 - i) for i, v in enumerate(d)) * 10 % 11 % 10
    d2 = sum(v * (11 - i) for i, v in enumerate(d + [d1])) * 10 % 11 % 10
    return f"{d1}{d2}"


def br_cpf_ok(value: str) -> bool:
    """Brazilian CPF (11 digits)."""
    if len(value) != 11 or not value.isdigit() or _all_same(value):
        return False
    return _cpf_digits(value[:9]) == value[9:]


_CNPJ_W1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_CNPJ_W2 = (6,) + _CNPJ_W1


def _cnpj_digits(twelve: str) -> str:
    values = [ord(c) - 48 for c in twelve]
    d1 = (11 - sum(w * v for w, v in zip(_CNPJ_W1, values, strict=True))) % 11 % 10
    d2 = (11 - sum(w * v for w, v in zip(_CNPJ_W2, values + [d1], strict=True))) % 11 % 10
    return f"{d1}{d2}"


def br_cnpj_ok(value: str) -> bool:
    """Brazilian CNPJ, numeric or the alphanumeric format issued from July 2026."""
    if len(value) != 14 or not value[12:].isdigit():
        return False
    if not re.fullmatch(r"[0-9A-Z]{12}", value[:12]) or _all_same(value):
        return False
    return _cnpj_digits(value[:12]) == value[12:]


# ---------------------------------------------------------------- Mexico

_MX_ALPHA = "0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ"
_MX_RFC_ALPHA = "0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ"
_CURP_RE = re.compile(r"[A-Z][AEIOUX][A-Z]{2}\d{6}[HMX][A-Z]{2}[B-DF-HJ-NP-TV-Z]{3}[0-9A-Z]\d")


def _valid_yymmdd(s: str) -> bool:
    try:
        yy, mm, dd = int(s[:2]), int(s[2:4]), int(s[4:6])
        date(2000 + yy, mm, dd)
    except ValueError:
        try:
            date(1900 + yy, mm, dd)
        except ValueError:
            return False
    return True


def mx_curp_ok(value: str) -> bool:
    """Mexican CURP (18 characters)."""
    if not _CURP_RE.fullmatch(value) or not _valid_yymmdd(value[4:10]):
        return False
    check = sum(_MX_ALPHA.index(c) * (18 - i) for i, c in enumerate(value[:17]))
    return str((10 - check % 10) % 10) == value[17]


def mx_rfc_check_digit(eleven_or_twelve: str) -> str:
    number = ("   " + eleven_or_twelve)[-12:]
    check = sum(_MX_RFC_ALPHA.index(n) * (13 - i) for i, n in enumerate(number))
    return _MX_RFC_ALPHA[(11 - check) % 11]


def mx_rfc_ok(value: str, *, strict: bool = False) -> bool:
    """Mexican RFC with homoclave (12 chars for companies, 13 for people).

    Many RFCs in circulation carry check digits that don't verify, so by
    default only structure and the embedded date are checked. ``strict``
    also checks the final digit.
    """
    if len(value) == 13:
        if not re.fullmatch(r"[A-Z&Ñ]{4}\d{6}[0-9A-Z]{3}", value):
            return False
        ymd = value[4:10]
    elif len(value) == 12:
        if not re.fullmatch(r"[A-Z&Ñ]{3}\d{6}[0-9A-Z]{3}", value):
            return False
        ymd = value[3:9]
    else:
        return False
    if not _valid_yymmdd(ymd):
        return False
    if strict:
        return mx_rfc_check_digit(value[:-1]) == value[-1]
    return True


# Institution codes published by Banxico (first three digits of a CLABE).
MX_BANK_CODES = frozenset(
    [
        "002",
        "006",
        "009",
        "012",
        "014",
        "019",
        "021",
        "030",
        "032",
        "036",
        "037",
        "042",
        "044",
        "058",
        "059",
        "060",
        "062",
        "072",
        "102",
        "103",
        "106",
        "108",
        "110",
        "112",
        "113",
        "116",
        "124",
        "126",
        "127",
        "128",
        "129",
        "130",
        "131",
        "132",
        "133",
        "134",
        "135",
        "136",
        "137",
        "138",
        "139",
        "140",
        "141",
        "143",
        "145",
        "147",
        "148",
        "149",
        "150",
        "151",
        "152",
        "153",
        "154",
        "155",
        "156",
        "157",
        "158",
        "159",
        "160",
        "166",
        "168",
        "600",
        "601",
        "602",
        "605",
        "606",
        "607",
        "608",
        "610",
        "613",
        "614",
        "615",
        "616",
        "617",
        "618",
        "619",
        "620",
        "621",
        "622",
        "623",
        "626",
        "627",
        "628",
        "629",
        "630",
        "631",
        "632",
        "633",
        "634",
        "636",
        "637",
        "638",
        "640",
        "642",
        "646",
        "647",
        "648",
        "649",
        "651",
        "652",
        "653",
        "655",
        "656",
        "659",
        "670",
        "677",
        "680",
        "683",
        "684",
        "685",
        "686",
        "689",
        "699",
        "703",
        "706",
        "710",
        "722",
        "723",
        "728",
        "901",
        "902",
    ]
)


def mx_clabe_ok(value: str) -> bool:
    """Mexican CLABE interbank account number (18 digits, known bank code)."""
    if len(value) != 18 or not value.isdigit() or value[:3] not in MX_BANK_CODES:
        return False
    w = (3, 7, 1)
    s = sum(int(d) * w[i % 3] % 10 for i, d in enumerate(value[:17]))
    return str((10 - s % 10) % 10) == value[17]


# ------------------------------------------------------------- Argentina

_CUIT_TYPES = ("20", "23", "24", "25", "26", "27", "30", "33", "34")
_W_5432 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def _cuit_digit(ten: str) -> str:
    check = sum(w * int(n) for w, n in zip(_W_5432, ten, strict=True)) % 11
    return "012345678990"[11 - check]


def ar_cuit_ok(value: str) -> bool:
    """Argentinian CUIT/CUIL (11 digits)."""
    if len(value) != 11 or not value.isdigit() or value[:2] not in _CUIT_TYPES:
        return False
    return _cuit_digit(value[:10]) == value[10]


def _cbu_digit(block: str) -> str:
    w = (3, 1, 7, 9)
    check = sum(int(n) * w[i % 4] for i, n in enumerate(reversed(block)))
    return str((10 - check) % 10)


def ar_cbu_ok(value: str) -> bool:
    """Argentinian CBU bank account number (22 digits)."""
    if len(value) != 22 or not value.isdigit():
        return False
    return _cbu_digit(value[:7]) == value[7] and _cbu_digit(value[8:21]) == value[21]


# -------------------------------------------------------------- Colombia

_NIT_W = (3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71)


def _nit_digit(body: str) -> str:
    s = sum(w * int(n) for w, n in zip(_NIT_W, reversed(body), strict=False)) % 11
    return "01987654321"[s]


def co_nit_ok(value: str) -> bool:
    """Colombian NIT with check digit (8 to 16 digits in total)."""
    if not value.isdigit() or not 8 <= len(value) <= 16:
        return False
    return _nit_digit(value[:-1]) == value[-1]


# ------------------------------------------------------------------ Peru


def _ruc_digit(ten: str) -> str:
    return str((11 - sum(w * int(n) for w, n in zip(_W_5432, ten, strict=True)) % 11) % 10)


def pe_ruc_ok(value: str) -> bool:
    """Peruvian RUC (11 digits)."""
    if len(value) != 11 or not value.isdigit() or value[:2] not in ("10", "15", "17", "20"):
        return False
    return _ruc_digit(value[:10]) == value[10]


# --------------------------------------------------------------- Uruguay


def _uy_ci_digit(seven: str) -> str:
    w = (2, 9, 8, 7, 6, 3, 4)
    s = sum(int(d) * w[i] for i, d in enumerate(seven.zfill(7)))
    return str((10 - s % 10) % 10)


def uy_ci_ok(value: str) -> bool:
    """Uruguayan cédula de identidad (6-7 digits plus check digit)."""
    if not value.isdigit() or not 7 <= len(value) <= 8:
        return False
    return _uy_ci_digit(value[:-1]) == value[-1]


# ------------------------------------------------------------ generators
# Used by the "fake" mode and by tests. They return compact values.


def gen_cl_rut(rng: random.Random) -> str:
    body = str(rng.randint(5_000_000, 26_000_000))
    return body + cl_rut_dv(body)


def gen_br_cpf(rng: random.Random) -> str:
    while True:
        nine = "".join(str(rng.randint(0, 9)) for _ in range(9))
        if not _all_same(nine):
            return nine + _cpf_digits(nine)


def gen_br_cnpj(rng: random.Random) -> str:
    twelve = "".join(str(rng.randint(0, 9)) for _ in range(8)) + "0001"
    return twelve + _cnpj_digits(twelve)


def gen_mx_curp(rng: random.Random) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    cons = "BCDFGHJKLMNPQRSTVWXYZ"
    states = ["AS", "BC", "CL", "DF", "JC", "MC", "NL", "PL", "QT", "VZ"]
    y = rng.randint(50, 99)
    m = rng.randint(1, 12)
    d = rng.randint(1, 28)
    base = (
        rng.choice(letters)
        + rng.choice("AEIOU")
        + rng.choice(letters)
        + rng.choice(letters)
        + f"{y:02d}{m:02d}{d:02d}"
        + rng.choice("HM")
        + rng.choice(states)
        + "".join(rng.choice(cons) for _ in range(3))
        + "0"
    )
    check = sum(_MX_ALPHA.index(c) * (18 - i) for i, c in enumerate(base))
    return base + str((10 - check % 10) % 10)


def gen_mx_rfc(rng: random.Random) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    head = "".join(rng.choice(letters) for _ in range(4))
    ymd = f"{rng.randint(50, 99):02d}{rng.randint(1, 12):02d}{rng.randint(1, 28):02d}"
    homo = rng.choice("123456789ABCDEFGHJKLMNPRSTUV") + rng.choice("123456789ABC")
    partial = head + ymd + homo
    return partial + mx_rfc_check_digit(partial)


def gen_mx_clabe(rng: random.Random) -> str:
    bank = rng.choice(["002", "012", "014", "021", "072", "137"])
    body = bank + "".join(str(rng.randint(0, 9)) for _ in range(14))
    w = (3, 7, 1)
    s = sum(int(d) * w[i % 3] % 10 for i, d in enumerate(body))
    return body + str((10 - s % 10) % 10)


def gen_ar_cuit(rng: random.Random) -> str:
    while True:
        ten = rng.choice(["20", "27", "30"]) + str(rng.randint(10_000_000, 45_000_000))
        dv = _cuit_digit(ten)
        if ar_cuit_ok(ten + dv):
            return ten + dv


def gen_ar_cbu(rng: random.Random) -> str:
    b1 = "".join(str(rng.randint(0, 9)) for _ in range(7))
    b2 = "".join(str(rng.randint(0, 9)) for _ in range(13))
    return b1 + _cbu_digit(b1) + b2 + _cbu_digit(b2)


def gen_co_nit(rng: random.Random) -> str:
    body = str(rng.randint(800_000_000, 999_999_999))
    return body + _nit_digit(body)


def gen_pe_ruc(rng: random.Random) -> str:
    ten = rng.choice(["10", "20"]) + str(rng.randint(10_000_000, 99_999_999))
    return ten + _ruc_digit(ten)


def gen_uy_ci(rng: random.Random) -> str:
    seven = str(rng.randint(1_000_000, 6_999_999))
    return seven + _uy_ci_digit(seven)


def gen_card(rng: random.Random) -> str:
    partial = rng.choice(["4", "51", "52", "53", "54", "55"])
    partial += "".join(str(rng.randint(0, 9)) for _ in range(15 - len(partial)))
    return partial + _luhn_digit(partial)


GENERATORS = {
    "CL_RUT": gen_cl_rut,
    "BR_CPF": gen_br_cpf,
    "BR_CNPJ": gen_br_cnpj,
    "MX_CURP": gen_mx_curp,
    "MX_RFC": gen_mx_rfc,
    "MX_CLABE": gen_mx_clabe,
    "AR_CUIT": gen_ar_cuit,
    "AR_CBU": gen_ar_cbu,
    "CO_NIT": gen_co_nit,
    "PE_RUC": gen_pe_ruc,
    "UY_CI": gen_uy_ci,
    "CARD": gen_card,
}
