"""Restore placeholders in streamed text, where a token may arrive in pieces."""

from __future__ import annotations

from .engine import Redactor

__all__ = ["StreamRestorer"]


class StreamRestorer:
    """Feed chunks of a streamed answer and get restored text back.

    A placeholder such as ``[[CL_RUT_1]]`` can be split across chunks
    (``"[[CL_"`` then ``"RUT_1]]"``). The restorer holds back the shortest
    tail that could still grow into a placeholder or a fake value, and
    releases it once it can tell.

    >>> r = Redactor(); _ = r.redact("RUT 12.345.678-5")
    >>> s = StreamRestorer(r)
    >>> s.feed("Tu RUT es [[CL_") + s.feed("RUT_1]] ok") + s.flush()
    'Tu RUT es 12.345.678-5 ok'
    """

    def __init__(self, redactor: Redactor, max_hold: int = 64) -> None:
        self.redactor = redactor
        self.max_hold = max_hold
        self._buf = ""

    def _targets(self) -> list[str]:
        return list(self.redactor.vault.originals)

    def _holdback(self, text: str) -> int:
        """Length of the longest suffix of ``text`` that is a proper prefix of a target."""
        targets = self._targets()
        if not targets:
            return 0
        longest = min(self.max_hold, max(len(t) for t in targets) - 1)
        for n in range(min(longest, len(text)), 0, -1):
            tail = text[-n:]
            if any(t.startswith(tail) and t != tail for t in targets):
                return n
            # Loose forms: a model may write "[CL_RUT_1]" or "<CL_RUT_1>".
            if (
                tail[0] in "[<"
                and n < 24
                and all(ch.isupper() or ch in "_[<0123456789 " for ch in tail)
            ):
                return n
        return 0

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        hold = self._holdback(self._buf)
        ready, self._buf = (self._buf[:-hold], self._buf[-hold:]) if hold else (self._buf, "")
        return self.redactor.restore(ready)

    def flush(self) -> str:
        out, self._buf = self.redactor.restore(self._buf), ""
        return out
