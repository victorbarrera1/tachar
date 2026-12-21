"""tachar: redact Latin American personal data before it reaches an LLM."""

from .engine import MODES, Redactor, Vault, redact
from .recognizers import KINDS, Finding, Recognizer, detect
from .stream import StreamRestorer

__version__ = "0.1.0"

__all__ = [
    "KINDS",
    "MODES",
    "Finding",
    "Recognizer",
    "Redactor",
    "StreamRestorer",
    "Vault",
    "detect",
    "redact",
]
