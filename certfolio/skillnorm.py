"""Unifica habilidades equivalentes (mayúsculas, acentos, guiones, es/en, siglas) al construir el sitio.
No modifica los registros guardados."""
from __future__ import annotations

import json
import unicodedata
from collections import Counter
from pathlib import Path

from .sanitize import clean_text

SEED = Path(__file__).with_name("skill_aliases.json")


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "").casefold().replace("-", " ").replace("_", " "))
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def _read(path) -> dict:
    try:
        data = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    if isinstance(data, dict):
        for k, v in data.items():
            name = clean_text(v, 80) if isinstance(v, str) else None
            key = fold(k) if isinstance(k, str) else ""
            if name and key:
                out[key] = name
    return out


def load_aliases(user_path=None) -> dict[str, str]:
    """Semilla incluida + archivo del usuario (data/skill_aliases.json); el del usuario manda."""
    aliases = _read(SEED)
    if user_path:
        aliases.update(_read(user_path))
    return aliases


class Normalizer:
    def __init__(self, aliases: dict[str, str], lists):
        self.aliases = aliases
        forms: dict[str, Counter] = {}
        for lst in lists:
            for s in lst or []:
                forms.setdefault(fold(s), Counter())[s] += 1
        self.display = {
            k: sorted(c, key=lambda s: (-c[s], not any(ch.isupper() for ch in s), s))[0] for k, c in forms.items()
        }

    def one(self, skill: str) -> str:
        key = fold(skill)
        return self.aliases.get(key) or self.display.get(key) or skill

    def many(self, skills) -> list[str]:
        out, seen = [], set()
        for s in skills or []:
            name = self.one(s)
            k = fold(name)
            if k not in seen:
                seen.add(k)
                out.append(name)
        return out


def normalize_lists(lists, aliases) -> list[list[str]]:
    lists = [list(x or []) for x in lists]
    n = Normalizer(aliases, lists)
    return [n.many(x) for x in lists]
