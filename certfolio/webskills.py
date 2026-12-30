"""Habilidades oficiales ("Skills you will gain" / "Tools you'll learn") de Coursera y edX.

Todo es texto no confiable: pasa por clean_text, con tope de longitud y de cantidad. Sin red aquí:
este módulo solo analiza texto/HTML; la descarga vive en enrich.py."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .sanitize import clean_text

MAX_ITEMS = 25
MAX_ITEM_LEN = 80
_APOS = "['’`]"
_SKILLS_H = re.compile(rf"^skills\s+you\s*(?:will|{_APOS}ll)\s+(?:gain|learn|acquire)\s*:?$", re.I)
_TOOLS_H = re.compile(rf"^tools\s+you\s*(?:will|{_APOS}ll)\s+learn\s*:?$", re.I)
_STOP = re.compile(
    rf"^(?:share\s+certificate|download\s+certificate|details\s+to\s+know|what\s+you{_APOS}ll\s+learn|about|instructors?|"
    r"course\s+certificates?\s+completed|syllabus|reviews?|offered\s+by|skills|tools|show\s+\d+\s+more|show\s+all.*|"
    r"see\s+all.*|view\s+all.*|verify\s+this\s+certificate.*)$", re.I)
_HOSTS = {"coursera.org": "coursera", "edx.org": "edx"}
_BLOCKED_TAGS = {"script", "style", "noscript", "template"}
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_HMARK = "\x00H\x00"  # marca de encabezado HTML: cualquier otro encabezado cierra la sección en curso


def provider_of(url) -> str | None:
    """'coursera' | 'edx' | None. Solo https y host exacto o subdominio real (nunca 'evil-coursera.org')."""
    try:
        parts = urlsplit(str(url or ""))
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.hostname:
        return None
    host = parts.hostname.lower()
    for base, name in _HOSTS.items():
        if host == base or host.endswith("." + base):
            return name
    return None


_PREFIX = re.compile(r"^(?:category|categoría|skill|tool)\s*:\s*", re.I)


def _items(lines: list[str]) -> list[str]:
    out, seen = [], set()
    for raw in lines:
        s = clean_text(raw.strip().lstrip("•·-–*▪ ").strip(), 400)
        s = clean_text(_PREFIX.sub("", s), 400) if s else None
        if not s or len(s) > MAX_ITEM_LEN:
            continue
        key = s.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
        if len(out) == MAX_ITEMS:
            break
    return out


def _is_sentence(s: str) -> bool:
    words = s.split()
    return len(words) >= 8 or (len(words) >= 4 and s.endswith((".", "!", "?")))


def parse_text(text: str) -> dict:
    """Solo la PRIMERA sección de cada tipo: la página trae después cursos recomendados y módulos con sus propias listas."""
    sections: dict[str, list[str]] = {"skills": [], "tools": []}
    seen_kinds: set[str] = set()
    current = None
    for line in str(text or "").splitlines():
        s = line.strip()
        heading = s.startswith(_HMARK)
        if heading:
            s = s[len(_HMARK):].strip()
        kind = "skills" if _SKILLS_H.match(s) else "tools" if _TOOLS_H.match(s) else None
        if kind:
            current = kind if kind not in seen_kinds else None
            seen_kinds.add(kind)
        elif current and s and (heading or _STOP.match(s) or _is_sentence(s)):
            current = None
        elif current and s:
            sections[current].append(s)
    return {"skills": _items(sections["skills"]), "tools": _items(sections["tools"])}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCKED_TAGS:
            self._skip += 1
        self.lines.append("\n" + (_HMARK if tag in _HEADINGS else ""))

    def handle_endtag(self, tag):
        if tag in _BLOCKED_TAGS and self._skip:
            self._skip -= 1
        self.lines.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.lines.append(data)


def parse_html(html: str) -> dict:
    p = _TextExtractor()
    try:
        p.feed(str(html or "")[:2_000_000])
        p.close()
    except Exception:  # HTML roto: se analiza lo que se haya leído
        pass
    return parse_text("".join(p.lines))


def parse_pasted(text: str) -> dict[str, dict]:
    """Bloques '## <título o ID de credencial>' seguidos del texto pegado de la página."""
    blocks: dict[str, list[str]] = {}
    ref = None
    for line in str(text or "").splitlines():
        if line.startswith("## "):
            ref = clean_text(line[3:], 200)
            if ref:
                blocks[ref] = []
        elif ref:
            blocks[ref].append(line)
    return {r: parse_text("\n".join(lines)) for r, lines in blocks.items()}
