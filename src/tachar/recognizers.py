"""Pattern recognizers for Latin American personal data.

Each recognizer pairs a regular expression with a validator. Formatted
values (``12.345.678-5``, ``123.456.789-09``) are distinctive and only need
their check digit. Bare digit runs are ambiguous, so they either need a
check digit plus a fitting length and prefix, or a keyword nearby
("RUT", "CPF", "DNI"...).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from . import checksums as c

__all__ = ["Finding", "Recognizer", "RECOGNIZERS", "KINDS", "detect"]


@dataclass(frozen=True)
class Finding:
    """One piece of personal data found in a text."""

    kind: str
    start: int
    end: int
    text: str
    score: float
    validated: bool

    @property
    def country(self) -> str | None:
        head = self.kind.split("_", 1)[0]
        return head if len(head) == 2 else None

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "score": round(self.score, 2),
            "validated": self.validated,
        }


Validator = Callable[[str], bool]


@dataclass(frozen=True)
class Recognizer:
    kind: str
    pattern: re.Pattern[str]
    validator: Validator | None
    score: float
    context: tuple[str, ...] = ()
    needs_context: bool = False
    description: str = ""


# Boundaries: not glued to other word characters, and a trailing period
# or comma is fine unless a digit follows (12.345 is not a sentence end).
_B = r"(?<![\w.\-/@])"
_E = r"(?![\w\-/@]|[.,]\d)"


def _rx(body: str, flags: int = 0) -> re.Pattern[str]:
    return re.compile(_B + "(?:" + body + ")" + _E, flags)


_CTX = {
    "CL_RUT": ("rut", "run", "r.u.t", "rol único", "rol unico"),
    "BR_CPF": ("cpf", "c.p.f"),
    "BR_CNPJ": ("cnpj",),
    "MX_CURP": ("curp",),
    "MX_RFC": ("rfc",),
    "MX_CLABE": ("clabe",),
    "AR_CUIT": ("cuit", "cuil", "c.u.i.t"),
    "AR_DNI": ("dni", "d.n.i", "documento"),
    "AR_CBU": ("cbu", "cvu"),
    "CO_NIT": ("nit",),
    "CO_CC": ("cédula", "cedula", "c.c", "cc"),
    "PE_RUC": ("ruc",),
    "PE_DNI": ("dni", "d.n.i"),
    "UY_CI": ("ci", "c.i", "cédula", "cedula"),
    "PHONE": (
        "tel",
        "teléfono",
        "telefono",
        "telefone",
        "fono",
        "cel",
        "celular",
        "móvil",
        "movil",
        "whatsapp",
        "wsp",
        "contacto",
    ),
}


def _phone_ok(digits: str) -> bool:
    """Plausible length for the country code it starts with."""
    if digits.startswith("1"):
        return len(digits) == 11 and digits[1] not in "01"
    return 10 <= len(digits) <= 13


def _ok_rut_any(v: str) -> bool:
    return c.cl_rut_ok(v)


RECOGNIZERS: tuple[Recognizer, ...] = (
    Recognizer(
        "EMAIL",
        re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?!\w)"),
        None,
        0.99,
        description="Email address",
    ),
    # ------------------------------------------------------------ Chile
    Recognizer(
        "CL_RUT",
        _rx(r"\d{1,2}\.\d{3}\.\d{3}-[\dkK]|\d{7,8}-[\dkK]"),
        _ok_rut_any,
        0.95,
        _CTX["CL_RUT"],
        description="Chilean RUT/RUN (formatted)",
    ),
    Recognizer(
        "CL_RUT",
        _rx(r"\d{7,8}[\dkK]"),
        _ok_rut_any,
        0.9,
        _CTX["CL_RUT"],
        needs_context=True,
        description="Chilean RUT/RUN without separators",
    ),
    # ----------------------------------------------------------- Brazil
    Recognizer(
        "BR_CPF",
        _rx(r"\d{3}\.\d{3}\.\d{3}-\d{2}"),
        c.br_cpf_ok,
        0.95,
        _CTX["BR_CPF"],
        description="Brazilian CPF (formatted)",
    ),
    Recognizer(
        "BR_CPF",
        _rx(r"\d{11}"),
        c.br_cpf_ok,
        0.6,
        _CTX["BR_CPF"],
        description="Brazilian CPF (11 digits)",
    ),
    Recognizer(
        "BR_CNPJ",
        _rx(r"[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}", re.I),
        c.br_cnpj_ok,
        0.95,
        _CTX["BR_CNPJ"],
        description="Brazilian CNPJ (formatted, numeric or alphanumeric)",
    ),
    Recognizer(
        "BR_CNPJ",
        _rx(r"\d{14}"),
        c.br_cnpj_ok,
        0.6,
        _CTX["BR_CNPJ"],
        description="Brazilian CNPJ (14 digits)",
    ),
    Recognizer(
        "BR_CNPJ",
        _rx(r"[0-9A-Z]{12}\d{2}", re.I),
        c.br_cnpj_ok,
        0.85,
        _CTX["BR_CNPJ"],
        needs_context=True,
        description="Brazilian alphanumeric CNPJ without separators",
    ),
    # ----------------------------------------------------------- Mexico
    Recognizer(
        "MX_CURP",
        _rx(r"[A-Z][AEIOUX][A-Z]{2}\d{6}[HMX][A-Z]{2}[B-DF-HJ-NP-TV-Z]{3}[0-9A-Z]\d", re.I),
        c.mx_curp_ok,
        0.97,
        _CTX["MX_CURP"],
        description="Mexican CURP",
    ),
    Recognizer(
        "MX_RFC",
        _rx(r"[A-ZÑ&]{3,4}[ -]?\d{6}[ -]?[A-Z0-9]{3}"),
        c.mx_rfc_ok,
        0.85,
        _CTX["MX_RFC"],
        description="Mexican RFC with homoclave",
    ),
    Recognizer(
        "MX_CLABE",
        _rx(r"\d{3}[ ]?\d{3}[ ]?\d{11}[ ]?\d"),
        c.mx_clabe_ok,
        0.8,
        _CTX["MX_CLABE"],
        description="Mexican CLABE bank account",
    ),
    # -------------------------------------------------------- Argentina
    Recognizer(
        "AR_CUIT",
        _rx(r"(?:20|23|24|25|26|27|30|33|34)-\d{8}-\d"),
        c.ar_cuit_ok,
        0.95,
        _CTX["AR_CUIT"],
        description="Argentinian CUIT/CUIL (formatted)",
    ),
    Recognizer(
        "AR_CUIT",
        _rx(r"(?:20|23|24|25|26|27|30|33|34)\d{9}"),
        c.ar_cuit_ok,
        0.6,
        _CTX["AR_CUIT"],
        description="Argentinian CUIT/CUIL (11 digits)",
    ),
    Recognizer(
        "AR_CBU",
        _rx(r"\d{22}"),
        c.ar_cbu_ok,
        0.85,
        _CTX["AR_CBU"],
        description="Argentinian CBU/CVU bank account",
    ),
    Recognizer(
        "AR_DNI",
        _rx(r"\d{1,2}\.\d{3}\.\d{3}|\d{7,8}"),
        None,
        0.75,
        _CTX["AR_DNI"],
        needs_context=True,
        description="Argentinian DNI (needs a keyword nearby)",
    ),
    # --------------------------------------------------------- Colombia
    Recognizer(
        "CO_NIT",
        _rx(r"\d{3}\.\d{3}\.\d{3}-\d|\d{9}-\d"),
        c.co_nit_ok,
        0.85,
        _CTX["CO_NIT"],
        description="Colombian NIT (formatted)",
    ),
    Recognizer(
        "CO_CC",
        _rx(r"\d{1,3}(?:\.\d{3}){1,3}|\d{6,10}"),
        None,
        0.75,
        _CTX["CO_CC"],
        needs_context=True,
        description="Colombian cédula de ciudadanía (needs a keyword nearby)",
    ),
    # ------------------------------------------------------------- Peru
    Recognizer(
        "PE_RUC",
        _rx(r"(?:10|15|17|20)\d{9}"),
        c.pe_ruc_ok,
        0.6,
        _CTX["PE_RUC"],
        description="Peruvian RUC",
    ),
    Recognizer(
        "PE_DNI",
        _rx(r"\d{8}"),
        None,
        0.75,
        _CTX["PE_DNI"],
        needs_context=True,
        description="Peruvian DNI (needs a keyword nearby)",
    ),
    # ---------------------------------------------------------- Uruguay
    Recognizer(
        "UY_CI",
        _rx(r"\d\.\d{3}\.\d{3}-\d"),
        c.uy_ci_ok,
        0.7,
        _CTX["UY_CI"],
        description="Uruguayan cédula (formatted)",
    ),
    Recognizer(
        "UY_CI",
        _rx(r"\d{7}-\d|\d{8}"),
        c.uy_ci_ok,
        0.8,
        _CTX["UY_CI"],
        needs_context=True,
        description="Uruguayan cédula without dots (needs a keyword nearby)",
    ),
    # ---------------------------------------------------------- generic
    Recognizer(
        "CARD",
        _rx(r"\d{4}(?:[ -]?\d{4}){2}[ -]?\d{1,7}"),
        c.card_ok,
        0.9,
        ("tarjeta", "cartão", "cartao", "card", "visa", "mastercard"),
        description="Payment card number (Luhn)",
    ),
    Recognizer(
        "PHONE",
        re.compile(
            r"(?<![\w+])\+(?:1|5[1-8]|59[1-8]|50[2-7])"
            r"[ -]?\(?\d{1,3}\)?(?:[ .-]?\d{2,5}){2,4}(?![\w]|[.,]\d|-\d)"
        ),
        _phone_ok,
        0.85,
        _CTX["PHONE"],
        description="Phone number in international format (+56, +55, +52...)",
    ),
    Recognizer(
        "PHONE",
        _rx(r"\(\d{2,3}\)[ ]?9?\d{4}-?\d{4}"),
        lambda v: 10 <= len(v) <= 12,
        0.8,
        _CTX["PHONE"],
        description="Phone number with area code in parentheses",
    ),
    Recognizer(
        "PHONE",
        _rx(r"9[ ]?\d{4}[ ]?\d{4}|\d{2,3}[ -]\d{3,4}[ -]\d{4}"),
        None,
        0.7,
        _CTX["PHONE"],
        needs_context=True,
        description="National phone number (needs a keyword nearby)",
    ),
)

KINDS: tuple[str, ...] = tuple(dict.fromkeys(r.kind for r in RECOGNIZERS))

_WORD = re.compile(r"[\wáéíóúñçãõ.]+", re.I)


def _has_context(text: str, start: int, end: int, words: Iterable[str], window: int = 40) -> bool:
    before = text[max(0, start - window) : start].lower()
    after = text[end : end + 12].lower()
    tokens = set(_WORD.findall(before)) | set(_WORD.findall(after))
    tokens |= {t.strip(".") for t in tokens}
    return any(w in tokens for w in words)


def _country_ok(kind: str, countries: set[str] | None) -> bool:
    if not countries:
        return True
    head = kind.split("_", 1)[0]
    return len(head) != 2 or head in countries


def detect(
    text: str,
    *,
    kinds: Iterable[str] | None = None,
    countries: Iterable[str] | None = None,
    min_score: float = 0.5,
    extra: Iterable[Recognizer] = (),
) -> list[Finding]:
    """Find personal data in ``text``.

    ``kinds`` limits the result to some kinds (``"CL_RUT"``, ``"EMAIL"``...),
    ``countries`` to some ISO country codes. Overlapping candidates are
    resolved in favour of a keyword match, then the higher score, then the
    longer span.
    """
    want = {k.upper() for k in kinds} if kinds else None
    where = {x.upper() for x in countries} if countries else None
    candidates: list[tuple[float, int, Finding]] = []
    for rec in (*RECOGNIZERS, *extra):
        if want and rec.kind not in want:
            continue
        if not _country_ok(rec.kind, where):
            continue
        for m in rec.pattern.finditer(text):
            raw = m.group(0)
            value = c.compact(raw)
            if rec.kind in ("EMAIL",):
                value = raw
            elif rec.kind == "PHONE":
                value = re.sub(r"\D", "", raw)
            validated = False
            if rec.validator is not None:
                if not rec.validator(value):
                    continue
                validated = rec.kind not in ("PHONE",)
            ctx = bool(rec.context) and _has_context(text, m.start(), m.end(), rec.context)
            if rec.needs_context and not ctx:
                continue
            score = rec.score
            if ctx and not rec.needs_context:
                score = min(0.99, score + 0.3)
            if score < min_score:
                continue
            f = Finding(rec.kind, m.start(), m.end(), raw, score, validated)
            candidates.append((1.0 if ctx else 0.0, len(raw), f))

    candidates.sort(key=lambda t: (t[0], t[2].score, t[1]), reverse=True)
    chosen: list[Finding] = []
    taken: list[tuple[int, int]] = []
    for _, _, f in candidates:
        if any(f.start < e and s < f.end for s, e in taken):
            continue
        chosen.append(f)
        taken.append((f.start, f.end))
    chosen.sort(key=lambda f: f.start)
    return chosen
