"""Redact, pseudonymize, mask or fake personal data, and restore it later."""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from . import checksums as c
from .recognizers import Finding, Recognizer, detect

__all__ = ["Mode", "Vault", "Redactor", "redact", "MODES"]

Mode = Literal["pseudonymize", "redact", "mask", "fake"]
MODES: tuple[str, ...] = ("pseudonymize", "redact", "mask", "fake")

TOKEN_RE = re.compile(r"\[\[\s*([A-Z]{2,5}(?:_[A-Z]{2,5})?_\d{1,5})\s*\]\]")
# Models sometimes drop one pair of brackets or switch to angle brackets.
LOOSE_TOKEN_RE = re.compile(r"[\[<]\s*([A-Z]{2,5}(?:_[A-Z]{2,5})?_\d{1,5})\s*[\]>]")


def _key(kind: str, text: str) -> str:
    if kind == "EMAIL":
        return f"{kind}:{text.lower()}"
    if kind == "PHONE":
        digits = re.sub(r"\D", "", text)
        return f"{kind}:{digits[-8:]}"
    return f"{kind}:{c.compact(text)}"


@dataclass
class Vault:
    """Two-way map between original values and their replacements.

    The vault holds the raw personal data, so keep it in memory or store it
    somewhere at least as protected as the data itself.
    """

    by_key: dict[str, str] = field(default_factory=dict)
    originals: dict[str, str] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=dict)

    def get(self, key: str) -> str | None:
        return self.by_key.get(key)

    def put(self, key: str, replacement: str, original: str) -> None:
        self.by_key[key] = replacement
        self.originals.setdefault(replacement, original)

    def next_number(self, kind: str) -> int:
        self.counters[kind] = self.counters.get(kind, 0) + 1
        return self.counters[kind]

    def __len__(self) -> int:
        return len(self.originals)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "by_key": self.by_key,
            "originals": self.originals,
            "counters": self.counters,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Vault:
        return cls(
            dict(data.get("by_key", {})),
            dict(data.get("originals", {})),
            dict(data.get("counters", {})),
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), "utf-8")

    @classmethod
    def load(cls, path: str | Path) -> Vault:
        p = Path(path)
        if not p.exists():
            return cls()
        return cls.from_dict(json.loads(p.read_text("utf-8")))


def _mask(text: str, keep: int) -> str:
    """Replace letters and digits with * but keep separators and the last ``keep``."""
    alnum = [i for i, ch in enumerate(text) if ch.isalnum()]
    hide = set(alnum[: max(0, len(alnum) - keep)])
    return "".join("*" if i in hide else ch for i, ch in enumerate(text))


def _reformat_like(template: str, compact_value: str) -> str:
    """Pour ``compact_value`` into the separators of ``template``."""
    out, it = [], iter(compact_value)
    for ch in template:
        if ch.isalnum():
            out.append(next(it, ""))
        else:
            out.append(ch)
    rest = "".join(it)
    return "".join(out) + rest


class Redactor:
    """Find and replace personal data, then put it back.

    >>> r = Redactor()
    >>> safe = r.redact("Mi RUT es 12.345.678-5")
    >>> safe
    'Mi RUT es [[CL_RUT_1]]'
    >>> r.restore("Listo, registré el [[CL_RUT_1]].")
    'Listo, registré el 12.345.678-5.'
    """

    def __init__(
        self,
        mode: Mode = "pseudonymize",
        *,
        kinds: Iterable[str] | None = None,
        countries: Iterable[str] | None = None,
        min_score: float = 0.5,
        vault: Vault | None = None,
        keep_last: int = 4,
        seed: str = "tachar",
        extra: Iterable[Recognizer] = (),
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; choose one of {', '.join(MODES)}")
        self.mode = mode
        self.kinds = list(kinds) if kinds else None
        self.countries = list(countries) if countries else None
        self.min_score = min_score
        self.vault = vault if vault is not None else Vault()
        self.keep_last = keep_last
        self.seed = seed
        self.extra = tuple(extra)
        self.last_findings: list[Finding] = []

    # -------------------------------------------------------------- detect
    def detect(self, text: str) -> list[Finding]:
        return detect(
            text,
            kinds=self.kinds,
            countries=self.countries,
            min_score=self.min_score,
            extra=self.extra,
        )

    # ------------------------------------------------------------- replace
    def _replacement(self, f: Finding) -> str:
        if self.mode == "redact":
            return f"[{f.kind}]"
        if self.mode == "mask":
            if f.kind == "EMAIL":
                user, _, domain = f.text.partition("@")
                return f"{user[:1]}***@{domain}"
            return _mask(f.text, self.keep_last)
        key = _key(f.kind, f.text)
        existing = self.vault.get(key)
        if existing is not None:
            return existing
        if self.mode == "fake" and f.kind in c.GENERATORS:
            digest = hashlib.sha256(f"{self.seed}:{key}".encode()).hexdigest()
            rng = random.Random(digest)
            want = len(c.compact(f.text))
            fake = c.GENERATORS[f.kind](rng)
            for _ in range(200):
                if len(fake) == want and fake != c.compact(f.text):
                    break
                fake = c.GENERATORS[f.kind](rng)
            replacement = _reformat_like(f.text, fake) if len(fake) == want else None
            if replacement is None or replacement in self.vault.originals:
                n = self.vault.next_number(f.kind)
                replacement = f"[[{f.kind}_{n}]]"
        elif self.mode == "fake" and f.kind == "EMAIL":
            n = self.vault.next_number(f.kind)
            replacement = f"person{n}@example.com"
        else:
            n = self.vault.next_number(f.kind)
            replacement = f"[[{f.kind}_{n}]]"
        self.vault.put(key, replacement, f.text)
        return replacement

    def redact(self, text: str) -> str:
        """Return ``text`` with every finding replaced."""
        findings = self.detect(text)
        self.last_findings = findings
        if not findings:
            return text
        out, pos = [], 0
        for f in findings:
            out.append(text[pos : f.start])
            out.append(self._replacement(f))
            pos = f.end
        out.append(text[pos:])
        return "".join(out)

    def redact_obj(self, obj: Any) -> Any:
        """Redact every string inside nested dicts and lists (keys are kept)."""
        if isinstance(obj, str):
            return self.redact(obj)
        if isinstance(obj, list):
            return [self.redact_obj(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.redact_obj(v) for k, v in obj.items()}
        return obj

    # ------------------------------------------------------------- restore
    def restore(self, text: str, *, loose: bool = True) -> str:
        """Put the original values back in ``text`` (pseudonymize and fake modes)."""
        if not self.vault.originals:
            return text
        originals = self.vault.originals

        def sub_token(m: re.Match[str]) -> str:
            token = f"[[{m.group(1)}]]"
            return originals.get(token, m.group(0))

        text = TOKEN_RE.sub(sub_token, text)
        if loose:
            text = LOOSE_TOKEN_RE.sub(sub_token, text)
        fakes = [r for r in originals if not r.startswith("[[")]
        if fakes:
            pattern = re.compile(
                "|".join(re.escape(r) for r in sorted(fakes, key=len, reverse=True))
            )
            text = pattern.sub(lambda m: originals[m.group(0)], text)
        return text

    def restore_obj(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self.restore(obj)
        if isinstance(obj, list):
            return [self.restore_obj(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.restore_obj(v) for k, v in obj.items()}
        return obj


def redact(text: str, mode: Mode = "redact", **kwargs: Any) -> str:
    """One-shot helper: ``tachar.redact("RUT 12.345.678-5")`` -> ``"RUT [CL_RUT]"``."""
    return Redactor(mode, **kwargs).redact(text)
