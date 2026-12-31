"""Reproceso de habilidades oficiales (Coursera/edX) de los registros ya guardados.

Prioridad: manual (data/skills_paste.txt) > web > imagen. Los registros solo se modifican con apply=True,
y ante cualquier fallo de red o de análisis el registro queda intacto."""
from __future__ import annotations

import re
import time
from collections import Counter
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
PROGRAM_KINDS = ("specialization", "professional-certificate")
OFFICIAL = ("web", "manual")
MAX_DERIVED = 25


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


_CRED = re.compile(r"^[A-Z0-9]{8,16}$")
_H = re.compile(r"<h[1-3][^>]*>(.*?)</h[1-3]>", re.I | re.S)
_SKILL_KEY = re.compile(r'"([A-Za-z_]*[Ss]kill[A-Za-z_]*)"\s*:')
_TAGS = re.compile(r"<[^>]+>")


def candidate_urls(rec: dict) -> list[str]:
    """URL registrada y, para Coursera, las reconstruidas con el ID de credencial (el PDF suele cortar la URL en dos líneas)."""
    urls: list[str] = []
    url = rec.get("verification_url")
    if provider_of(url):
        urls.append(url)
    cred = str(rec.get("credential_id") or "").strip().upper()
    if _CRED.match(cred) and (provider_of(url) == "coursera" or (not url and rec.get("issuer"))):
        kind = rec.get("kind")
        segs = {"specialization": ["specialization/", "", "professional-cert/"],
                "professional-certificate": ["professional-cert/", "specialization/", ""]}.get(kind, ["", "specialization/", "professional-cert/"])
        for seg in segs:
            cand = f"https://coursera.org/verify/{seg}{cred}"
            if cand not in urls:
                urls.append(cand)
    return urls


def diagnose(rec: dict, url: str, html: str) -> str:
    """Resumen corto de una página sin habilidades detectadas, para pegarlo en un reporte (sin el HTML completo)."""
    title = _page_title(html) or "-"
    heads = [re.sub(r"\s+", " ", _TAGS.sub("", h)).strip()[:60] for h in _H.findall(html[:1_500_000])][:12]
    keys = sorted(set(_SKILL_KEY.findall(html[:2_000_000])))[:8]
    text = re.sub(r"\s+", " ", _TAGS.sub(" ", re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html[:1_500_000])))
    snippets = [text[max(0, m.start() - 40):m.start() + 100] for m in re.finditer(r"(?i)skill", text)][:4]
    return (f"## {rec['id']} | {rec.get('title')} | {rec.get('kind')}\nurl: {url}\nbytes: {len(html)} | title: {title}\n"
            f"headings: {heads}\njson-keys: {keys}\nsnippets: {snippets}\n")


def _is_generic_home(html: str) -> bool:
    """Coursera responde 200 con su página de inicio a URLs de verificación inexistentes."""
    title = _TITLE.search(html[:200_000])
    return bool(title and re.match(r"\s*Coursera\s*\|\s*Online Courses", re.sub(r"&amp;", "&", title.group(1))))


def _web(rec: dict, fetch, debug_dir) -> dict:
    """Lee la URL registrada. Las variantes reconstruidas solo se prueban si esa URL falla o devuelve la página de inicio."""
    first_error, first_page = None, None
    for url in candidate_urls(rec):
        try:
            html = fetch(url)
        except (FetchError, UnsafeURL, OSError) as exc:
            first_error = first_error or exc
            continue
        if first_page is None:
            first_page = (url, html)
            if debug_dir:
                Path(debug_dir).mkdir(parents=True, exist_ok=True)
                (Path(debug_dir) / f"{rec['id']}.html").write_text(html, "utf-8")
        got = parse_html(html)
        if not got["skills"] and not got["tools"]:
            if _is_generic_home(html):  # el título de inicio también lo llevan las verify reales: solo cuenta si no hay lista
                continue
            link = find_course_link(html, url, rec.get("title"))
            if link and link != url:
                html2 = fetch(link)
                if debug_dir:
                    (Path(debug_dir) / f"{rec['id']}.course.html").write_text(html2, "utf-8")
                page_title = _page_title(html2)
                # la página seguida debe ser la de ESTE curso; si declara otro título, se descarta
                if page_title is None or _jaccard(_tokens(page_title), _tokens(rec.get("title"))) >= 0.5:
                    got = parse_html(html2)
        if got["skills"] or got["tools"]:
            return got
        break  # página válida sin sección: probar variantes no ayuda
    if first_page is None:
        if first_error:
            raise first_error
        raise FetchError("sin URL de verificación utilizable")
    if debug_dir:
        with open(Path(debug_dir) / "diagnostico.txt", "a", encoding="utf-8") as fh:
            fh.write(diagnose(rec, *first_page) + "\n")
    return {"skills": [], "tools": []}


def run_enrich(store: Store, fetch, pasted: dict, *, apply: bool, only: str | None = None,
               pause: float = 0.0, debug_dir=None, pending: bool = False, progress=None) -> list[dict]:
    results: list[dict] = []
    overlay: dict[str, dict] = {}  # habilidades oficiales leídas en esta corrida (también en simulación)
    to_derive: list[tuple[dict, dict]] = []
    fetched = False

    def one(rec: dict, out: dict, manual) -> None:
        nonlocal fetched
        if manual:
            official, source = manual, "manual"
        elif rec.get("skills_source") == "manual":
            out.update(status="skipped", message="habilidades manuales; no se tocan")
            return
        else:
            if pause and fetched:
                time.sleep(pause)
            fetched = True
            try:
                official, source = _web(rec, fetch, debug_dir), "web"
            except (FetchError, UnsafeURL, OSError) as exc:
                out.update(status="error", message=str(exc)[:200])
                return
        if not official["skills"] and not official["tools"]:
            out.update(status="no-official", message="la página no trae 'Skills you will gain' ni 'Tools you'll learn' de este curso")
            if source == "web" and rec.get("kind") in PROGRAM_KINDS:
                to_derive.append((rec, out))
            if source == "web" and rec.get("skills_source") == "web" and rec.get("skills_image") is not None:
                # datos web de una versión anterior que ya no se pueden confirmar: mejor lo de la imagen que algo dudoso
                out["status"] = "reverted"
                if apply:
                    back = {k: v for k, v in rec.items() if k != "skills_source"}
                    back.update(skills=list(rec["skills_image"]), tools=[])
                    store._write(back)
            return
        overlay[rec["id"]] = official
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
            return
        out["status"] = "updated"
        if apply:
            store._write(new)  # se escribe registro a registro: una interrupción no pierde lo ya hecho

    for rec in sorted(store.load_all(), key=lambda r: r["id"]):
        if only and rec["id"] != only:
            continue
        if pending and rec.get("skills_source"):
            continue
        manual = _paste_match(rec, pasted)
        if not manual and not provider_of(rec.get("verification_url")):
            continue
        out = {"id": rec["id"], "title": rec.get("title"), "status": "", "source": None, "message": "",
               "before": len(rec.get("skills") or []), "after": None}
        results.append(out)
        one(rec, out, manual)
        if progress:
            progress(out)
    _derive_programs(store, to_derive, overlay, apply)
    return results


def _ranked(per_child: list[list[str]]) -> list[str]:
    """Unión sin repetidos (sin distinguir mayúsculas), más frecuentes primero; en empate, orden de aparición."""
    count: Counter = Counter()
    names: dict[str, str] = {}
    for items in per_child:
        for item in items:
            key = item.casefold()
            names.setdefault(key, item)
            count[key] += 1
    return [names[k] for k in sorted(names, key=lambda k: -count[k])][:MAX_DERIVED]


def _derive_programs(store: Store, pending: list[tuple[dict, dict]], overlay: dict, apply: bool) -> None:
    """Una especialización cuya página no trae lista propia muestra la unión de las habilidades OFICIALES de sus cursos."""
    if not pending:
        return
    everyone = store.load_all()
    for rec, out in pending:
        offs = []
        for child in everyone:
            if rec["id"] not in (child.get("parents") or []):
                continue
            off = overlay.get(child["id"])
            if off is None and child.get("skills_source") in OFFICIAL:
                off = {"skills": child.get("skills") or [], "tools": child.get("tools") or []}
            if off:
                offs.append(off)
        skills = _ranked([o["skills"] for o in offs])
        if not skills:
            continue
        new = dict(rec)
        if "skills_image" not in new and not rec.get("skills_source"):
            new["skills_image"] = list(rec.get("skills") or [])
        new.update(skills=skills, tools=_ranked([o["tools"] for o in offs]), skills_source="web-courses")
        out.update(status="derived", source="web-courses", after=len(skills),
                   message="unión de las habilidades oficiales de sus cursos")
        if apply:
            store._write(new)
