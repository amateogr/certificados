"""One-off importer: certificates table of a CV (.md) -> data/certificates/*.json.

Only what the CV states is used (title, issuer, date, verification URL). Skills are taken from the
title keywords only. Records go through the same normalize_record() as the automatic pipeline.

Usage: python scripts/import_cv_md.py CV.md [--dry-run]
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from certfolio.schema import normalize_record  # noqa: E402
from certfolio.store import Store  # noqa: E402

MONTHS = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}
SECTION_CATEGORY = {"1": "Ingeniería de software", "2": "Matemáticas y estadística", "3": "Finanzas cuantitativas", "4": "Ciencia de datos e IA"}
SKILL_KEYWORDS = [  # (regex on title, skill) - only terms literally present in the title
    (r"\bpython\b", "Python"), (r"\bjava\b(?!script)", "Java"), (r"\bjavascript\b", "JavaScript"), (r"\bsql\b", "SQL"),
    (r"\bc#", "C#"), (r"\bgo\b \(", "Go"), (r"\bnode\b", "Node"), (r"\bcss\b", "CSS"), (r"\bhtml\b", "HTML"),
    (r"\bc for everyone\b", "C"), (r"algorithm", "Algoritmos"), (r"data structures", "Estructuras de datos"),
    (r"dynamic programming", "Programación dinámica"), (r"graph", "Teoría de grafos"), (r"probability", "Probabilidad"),
    (r"combinatorics", "Combinatoria"), (r"number theory", "Teoría de números"), (r"cryptograph", "Criptografía"),
    (r"linear algebra", "Álgebra lineal"), (r"\balgebra\b", "Álgebra"), (r"calculus|derivatives", "Cálculo"),
    (r"game theory", "Teoría de juegos"), (r"machine learning", "Machine Learning"), (r"prompt", "Prompt engineering"),
    (r"generative ai", "IA generativa"), (r"cybersecurity", "Ciberseguridad"), (r"blockchain", "Blockchain"),
    (r"quantum mechanics", "Mecánica cuántica"), (r"thermodynamics", "Termodinámica"), (r"big data", "Big Data"),
    (r"data science", "Ciencia de datos"), (r"corporate finance", "Finanzas corporativas"), (r"behavioral finance", "Finanzas conductuales"),
    (r"microeconomics", "Microeconomía"), (r"software engineering", "Ingeniería de software"), (r"quantitative modeling", "Modelado cuantitativo"),
    (r"biology", "Biología"), (r"web design", "Diseño web"),
]


def category_for(title: str, section: str) -> str:
    t = title.lower()
    if "cybersecurity" in t:
        return "Ciberseguridad"
    if re.search(r"web design", t):
        return "Diseño y multimedia"
    if re.search(r"big data|data science", t):
        return "Ciencia de datos e IA"
    if re.search(r"quantum|thermodynamics|big bang|dark energy|biology|little stuff|big stuff|specialty topics", t):
        return "Ciencias"
    if re.search(r"game theory", t):
        return "Matemáticas y estadística"
    if re.search(r"narrative economics|microeconomics|corporate finance|software ate finance|financial technology|payment|raising capital|investment technology|blockchain", t):
        return "Negocios" if "narrative" in t or "microeconomics" in t or "corporate" in t else "Finanzas cuantitativas"
    return SECTION_CATEGORY[section]


def parse_date(s: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2}) (\w{3}) (\d{4})", s.strip())
    if not m or m[2] not in MONTHS:
        return None
    return f"{int(m[3]):04d}-{MONTHS[m[2]]:02d}-{int(m[1]):02d}"


def parse_rows(md: str):
    start = md.index("## Certificaciones")
    end = md.find("\n## ", start + 5)
    section = None
    for line in md[start: end if end != -1 else None].splitlines():
        h = re.match(r"### (\d+)\.", line)
        if h:
            section = h[1]
            continue
        if not line.startswith("|") or section is None or line.startswith("|---") or line.startswith("| Credencial"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        title, issuer, date, ver = cells[:4]
        url = re.search(r"\((https://[^)\s]+)\)", ver)
        spec = title.startswith("**Especialización:")
        title = re.sub(r"^↳\s*", "", title).replace("**", "")
        title = re.sub(r"^Especialización:\s*(.*?)\s*\(\d+ cursos\)$", r"\1 (Especialización)", title)
        title = re.sub(r"\s*\(insignia verificada\)$", "", title)
        yield {"title": title, "issuer": issuer, "date": parse_date(date), "url": url[1] if url else None,
               "annex": None if url else ver, "section": section, "spec": spec}


def skills_for(title: str) -> list[str]:
    out = []
    for rx, skill in SKILL_KEYWORDS:
        if re.search(rx, title, re.IGNORECASE) and skill not in out:
            out.append(skill)
    return out[:6]


def main(path: str, dry: bool) -> None:
    store = Store(ROOT)
    today = dt.date(2026, 12, 15)
    made = skipped = 0
    for r in parse_rows(Path(path).read_text("utf-8")):
        if r["url"]:
            sha = hashlib.sha256(r["url"].encode()).hexdigest()
            source = {"type": "url", "name": None, "url": r["url"], "sha256": sha}
        else:
            sha = hashlib.sha256(f"cv-annex:{r['title']}|{r['issuer']}".encode()).hexdigest()
            source = {"type": "file", "name": f"CV · {r['annex']}", "url": None, "sha256": sha}
        raw = {
            "title": r["title"], "issuer": r["issuer"], "issue_date": r["date"], "expiry_date": None,
            "category": category_for(r["title"], r["section"]), "skills": skills_for(r["title"]),
            "credential_id": None, "verification_url": r["url"], "language": "en" if r["url"] else None, "summary": None,
            "confidence": {"title": 0.9, "issuer": 0.9, "issue_date": 0.9 if r["date"] else 0.0, "category": 0.7, "skills": 0.5},
        }
        rec, issues = normalize_record(raw, source, today=today, min_confidence=0.7)
        rec["issues"] = issues + ["Importado del CV del usuario; no contrastado con la página de verificación."]
        rec["status"] = "ok" if rec["title"] and rec["issuer"] else "needs-review"
        if store.has(rec["id"]):
            skipped += 1
            continue
        if not dry:
            store.save(rec, None, None, None)
        made += 1
        print(f"{rec['status']:<12} {rec['issue_date'] or '—':<10} {rec['issuer'][:26]:<26} {rec['category'][:22]:<22} {rec['title'][:60]}")
    print(f"\n{'would create' if dry else 'created'}: {made} | already present: {skipped}")


if __name__ == "__main__":
    main(sys.argv[1], "--dry-run" in sys.argv)
