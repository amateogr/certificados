"""Parser del CV (markdown, ES) -> elementos estructurados.

Entrada de confianza (documento propio del usuario), pero se valida igualmente:
solo URLs https, fechas reales, sin hijos huérfanos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urldefrag, urlsplit

_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12,
}
_DATE_RE = re.compile(r"^(\d{1,2}) ([a-z]+) (\d{4})$")
_LINK_RE = re.compile(r"^\[[^\]]*\]\(([^)\s]+)\)$")
_ANNEX_RE = re.compile(r"^Anexo (\d{1,2})$")
_NCOURSES_RE = re.compile(r"\s*\((\d+) cursos?\)\s*$")
_BADGE_RE = re.compile(r"\s*\(insignia verificada\)\s*$")
_YEARS_RE = re.compile(r"\s*\((\d{4}(?:\s*,\s*\d{4})*)\)\s*$")


@dataclass
class CvItem:
    key: str
    title: str
    kind: str
    issuer: str
    issue_date: str | None
    url: str | None
    annex: int | None
    section: int
    raw: str
    n_courses: int | None = None
    parent_keys: list[str] = field(default_factory=list)


@dataclass
class Recognition:
    text: str
    years: list[str]
    raw: str


def parse_es_date(s: str) -> str | None:
    s = s.strip().lower()
    if s in ("", "—", "-", "–"):
        return None
    m = _DATE_RE.match(s)
    if not m or m.group(2) not in _MONTHS:
        raise ValueError(f"fecha no válida: {s!r}")
    try:
        return date(int(m.group(3)), _MONTHS[m.group(2)], int(m.group(1))).isoformat()
    except ValueError as e:
        raise ValueError(f"fecha no válida: {s!r}") from e


def _section_lines(md: str, heading_prefix: str) -> list[str]:
    out: list[str] = []
    inside = False
    for line in md.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower().startswith(heading_prefix.lower())
            continue
        if inside:
            out.append(line)
    return out


def _verification(cell: str) -> tuple[str | None, int | None]:
    cell = cell.strip()
    m = _ANNEX_RE.match(cell)
    if m:
        return None, int(m.group(1))
    m = _LINK_RE.match(cell)
    if not m:
        raise ValueError(f"verificación no reconocida: {cell!r}")
    url = urldefrag(m.group(1).strip())[0]
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError(f"URL no https: {url!r}")
    return url, None


def _kind_for(url: str | None, annex: int | None, child: bool) -> str:
    if annex is not None:
        return "certificate"
    host = urlsplit(url).hostname or ""
    if "credly.com" in host:
        return "badge"
    if child or "coursera.org" in host:
        return "course"
    return "certificate"


def parse_cv_markdown(md: str) -> list[CvItem]:
    items: dict[str, CvItem] = {}
    section = 0
    parent: str | None = None
    for line in _section_lines(md, "Certificaciones"):
        line = line.rstrip()
        h = re.match(r"^###\s+(\d+)\.", line)
        if h:
            section, parent = int(h.group(1)), None
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4 or set(line) <= set("|-: ") or cells[0].lower() == "credencial" \
                or cells[0] in ("a",):
            continue
        name, issuer, date_s, verif = cells
        child = name.startswith("↳")
        title = name.lstrip("↳").strip()
        kind = None
        n_courses = None
        m = _NCOURSES_RE.search(title)
        if m:
            n_courses = int(m.group(1))
            title = _NCOURSES_RE.sub("", title)
        if title.startswith("**"):
            title = title.strip("*").strip()
            if title.startswith("Especialización:"):
                kind, title = "specialization", title.split(":", 1)[1].strip()
            elif title.startswith("Certificado profesional:"):
                kind, title = "professional-certificate", title.split(":", 1)[1].strip()
        title = _BADGE_RE.sub("", title).strip()
        url, annex = _verification(verif)
        key = url or f"annex-{annex}"
        if child and parent is None:
            raise ValueError(f"curso hijo sin padre: {title!r}")
        if kind is None:
            kind = _kind_for(url, annex, child)
        if key in items:
            existing = items[key]
            if child and parent and parent not in existing.parent_keys:
                existing.parent_keys.append(parent)
        else:
            items[key] = CvItem(
                key=key, title=title, kind=kind, issuer=issuer,
                issue_date=parse_es_date(date_s), url=url, annex=annex,
                section=section, raw=" | ".join(cells), n_courses=n_courses,
                parent_keys=[parent] if child and parent else [],
            )
        if not child:
            parent = key if kind in ("specialization", "professional-certificate") else None
    return list(items.values())


def parse_recognitions(md: str) -> list[Recognition]:
    out: list[Recognition] = []
    for line in _section_lines(md, "Olimpiadas y Reconocimientos"):
        line = line.strip()
        if not line.startswith("- "):
            continue
        raw = line[2:].strip()
        text = raw.replace("**", "").strip()
        years: list[str] = []
        m = _YEARS_RE.search(text)
        if m:
            years = [y.strip() for y in m.group(1).split(",")]
            text = text[: m.start()].strip()
        out.append(Recognition(text=text, years=years, raw=raw))
    return out
