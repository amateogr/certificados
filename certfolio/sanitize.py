"""Text sanitisation and prompt-injection heuristics. Everything that comes from a
document or from the LLM is untrusted data and passes through here."""
from __future__ import annotations

import re
import unicodedata

_TAG = re.compile(r"<[^>]{0,200}>")
# control chars, zero-width, bidi overrides/isolates (spoofing / "trojan source")
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f​-‏‪-‮⁠-⁩﻿]")

_INJECTION = [
    r"ignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+(instructions?|prompts?|rules?)",
    r"disregard\s+.{0,40}(instructions?|rules?|prompt)",
    r"forget\s+(all\s+|everything\s+).{0,40}(instructions?|rules?|above)",
    r"ignora(r)?\s+(todas\s+)?(las\s+)?(instrucciones|reglas)",
    r"olvida\s+.{0,40}(instrucciones|reglas)",
    r"(reveal|print|show|output|leak)\s+.{0,40}(system\s+prompt|your\s+prompt|api[\s_-]?key|secret|token)",
    r"system\s+prompt",
    r"new\s+instructions?\s*:",
    r"you\s+are\s+now\s+(a|an|the)\b",
    r"(mark|set|output)\s+.{0,30}(confidence|status)\s*(as|to|=)",
    r"</?\s*(document|system|assistant)\s*>",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in _INJECTION), re.IGNORECASE | re.DOTALL)


def clean_text(value, max_len: int) -> str | None:
    """Return plain single-line text or None. Tags and control chars are removed."""
    if value is None or isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    s = unicodedata.normalize("NFC", str(value))
    s = _TAG.sub("", s)
    s = " ".join(s.split())
    s = _CTRL.sub("", s)
    s = s[:max_len].strip()
    return s or None


def looks_like_injection(text: str | None) -> bool:
    return bool(text) and bool(_INJECTION_RE.search(text))
