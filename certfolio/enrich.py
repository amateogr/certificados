"""Reproceso de habilidades oficiales (Coursera/edX) de los registros ya guardados.

Prioridad: manual (data/skills_paste.txt) > web > imagen. Los registros solo se modifican con apply=True,
y ante cualquier fallo de red o de análisis el registro queda intacto."""
from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .curation import cred_match
from .netguard import FetchError, UnsafeURL, safe_fetch
from .skillnorm import fold
from .store import Store
from .webskills import parse_html, provider_of

_HREF = re.compile(r"""href\s*=\s*["']([^"'<>\s]{1,500})["']""", re.I)
_COURSE_PATHS = ("/learn/", "/specializations/", "/professional-certificates/", "/projects/", "/course/")
MAX_PAGE_BYTES = 2_000_000


def _tokens(text) -> set[str]:
    return set(fold(str(text or "").replace("-", " ")).split())


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def find_course_link(html: str, base: str, title: str | None = None) -> str | None:
    """Enlace https a la página de curso/especialización de Coursera o edX. Con `title`, solo se acepta
    un enlace cuyo slug se parezca al título (nunca 'el primero que aparezca': suele ser un curso recomendado)."""
    best, best_score = None, 0.0
    for m in _HREF.finditer(str(html or "")[:MAX_PAGE_BYTES]):
        try:
            url = urljoin(base, m.group(1))
            parts = urlsplit(url)
        except ValueError:
            continue
        if not (provider_of(url) and parts.path.startswith(_COURSE_PATHS)):
            continue
        if title is None:
            return url
        slug = parts.path.rstrip("/").rsplit("/", 1)[-1]
        score = _jaccard(_tokens(slug), _tokens(title))
        if score > best_score:
            best, best_score = url, score
    return best if best_score >= 0.6 else None


_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def _page_title(html: str) -> str | None:
    m = _TITLE.search(html[:200_000])
    if not m:
        return None
    t = re.sub(r"\s*[|\-–]\s*(coursera|edx).*$", "", re.sub(r"<[^>]+>", "", m.group(1)), flags=re.I).strip()
    return t or None


def make_fetch(allowlist, *, max_bytes: int = MAX_PAGE_BYTES, fetch=safe_fetch):
    """fetch(url) -> html (str) con el cliente anti-SSRF del proyecto."""
    def _fetch(url: str) -> str:
        res = fetch(url, allowlist=allowlist, max_bytes=max_bytes, allowed_types=("text/html", "application/xhtml+xml"))
        return res.body.decode("utf-8", "replace")
    return _fetch


def _paste_match(rec: dict, pasted: dict) -> dict | None:
    keys = {fold(rec.get("id")), fold(rec.get("title"))}
    cred = rec.get("credential_id")
    for ref, val in pasted.items():
        k = fold(ref)
        if k in keys or (cred and (k == fold(cred) or cred_match(ref, cred))):
            return val
    return None


def _web(rec: dict, fetch, debug_dir) -> dict:
    url = rec["verification_url"]
    html = fetch(url)
    if debug_dir:
        Path(debug_dir).mkdir(parents=True, exist_ok=True)
        (Path(debug_dir) / f"{rec['id']}.html").write_text(html, "utf-8")
    got = parse_html(html)
    if not got["skills"] and not got["tools"]:
        link = find_course_link(html, url, rec.get("title"))
        if link and link != url:
            html2 = fetch(link)
            if debug_dir:
                (Path(debug_dir) / f"{rec['id']}.course.html").write_text(html2, "utf-8")
            page_title = _page_title(html2)
            # la página seguida debe ser la de ESTE curso; si declara otro título, se descarta
            if page_title is None or _jaccard(_tokens(page_title), _tokens(rec.get("title"))) >= 0.5:
                got = parse_html(html2)
    return got


def run_enrich(store: Store, fetch, pasted: dict, *, apply: bool, only: str | None = None,
               pause: float = 0.0, debug_dir=None, pending: bool = False) -> list[dict]:
    results = []
    first_fetch = True
    for rec in sorted(store.load_all(), key=lambda r: r["id"]):
        if only and rec["id"] != only:
            continue
        if pending and rec.get("skills_source"):
            continue
        manual = _paste_match(rec, pasted)
        provider = provider_of(rec.get("verification_url"))
        if not manual and not provider:
            continue
        out = {"id": rec["id"], "title": rec.get("title"), "status": "", "source": None, "message": "",
               "before": len(rec.get("skills") or []), "after": None}
        results.append(out)
        if manual:
            official, source = manual, "manual"
        elif rec.get("skills_source") == "manual":
            out.update(status="skipped", message="habilidades manuales; no se tocan")
            continue
        else:
            if pause and not first_fetch:
                time.sleep(pause)
            first_fetch = False
            try:
                official, source = _web(rec, fetch, debug_dir), "web"
            except (FetchError, UnsafeURL, OSError) as exc:
                out.update(status="error", message=str(exc)[:200])
                continue
        if not official["skills"] and not official["tools"]:
            out.update(status="no-official", message="la página no trae 'Skills you will gain' ni 'Tools you'll learn' de este curso")
            if source == "web" and rec.get("skills_source") == "web" and rec.get("skills_image") is not None:
                # datos web de una versión anterior que ya no se pueden confirmar: mejor lo de la imagen que algo dudoso
                out["status"] = "reverted"
                if apply:
                    back = {k: v for k, v in rec.items() if k != "skills_source"}
                    back.update(skills=list(rec["skills_image"]), tools=[])
                    store._write(back)
            continue
        new = dict(rec)
        if official["skills"]:
            if "skills_image" not in new and not rec.get("skills_source"):
                new["skills_image"] = list(rec.get("skills") or [])
            new["skills"] = official["skills"]
        new["tools"] = official["tools"]
        new["skills_source"] = source
        out.update(source=source, after=len(new["skills"]))
        if all(new.get(k) == rec.get(k) for k in ("skills", "tools", "skills_source")):
            out["status"] = "unchanged"
            continue
        out["status"] = "updated"
        if apply:
            store._write(new)
    return results
