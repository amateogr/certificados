#!/usr/bin/env python3
"""Importa el CV (markdown ES + PDF con anexos) al almacén de certfolio.

Uso:  python scripts/import_cv.py CV_ES.md CV_ES.pdf [--root .]

No hay LLM ni red: los datos salen del propio CV del usuario (extractor determinista
= cvimport + cvenrich + JSON de anexos de este fichero) y pasan por el MISMO camino
de validación que cualquier registro (extract_certificate -> normalize_record -> Store).
Habilidades derivadas del título => confianza 0.5. Idempotente (id = sha256 de la fuente).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from certfolio.config import load_config  # noqa: E402
from certfolio.cvenrich import enrich  # noqa: E402
from certfolio.cvimport import parse_cv_markdown, parse_recognitions  # noqa: E402
from certfolio.extract import extract_certificate  # noqa: E402
from certfolio.sources import Source, load_file  # noqa: E402
from certfolio.store import Store  # noqa: E402

CONF = {"title": 0.95, "issuer": 0.95, "issue_date": 0.95, "expiry_date": 0.9, "category": 0.8, "skills": 0.5}
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]


class Canned:
    """Proveedor que devuelve el JSON que le pasamos (sustituye al LLM)."""
    def __init__(self):
        self.payload: dict = {}

    def complete(self, system, user, image=None):
        return json.dumps(self.payload, ensure_ascii=False)


def canon_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:12]


def platform(url: str) -> str:
    return next((n for h, n in (("coursera.org", "Coursera"), ("hackerrank.com", "HackerRank"),
                                ("credly.com", "Credly")) if h in url), "la plataforma")


KIND_ES = {"specialization": "Especialización", "professional-certificate": "Certificado profesional",
           "course": "Curso", "badge": "Insignia", "certificate": "Certificado"}

# Anexos: (página inicial, página final, título, emisor, fecha, categoría, habilidades, id credencial, idioma, resumen, texto de fecha esperado)
ANNEXES = [
    (8, 8, "AI Fluency: Framework & Foundations", "Anthropic", None, "Ciencia de datos e IA", ["Fluidez en IA"], None, "en", "Certificado del curso de Anthropic.", None),
    (9, 9, "Claude 101", "Anthropic", None, "Ciencia de datos e IA", ["Claude", "IA generativa"], None, "en", "Certificado del curso de Anthropic.", None),
    (10, 10, "Cómo crear y lanzar una empresa (Parte I)", "Santander X", "2026-11-10", "Negocios", ["Emprendimiento"], "SX-2026-1110000428640", "es", "Curso de 3 horas y 2 módulos; certificado de finalización.", "10 de noviembre de 2026"),
    (11, 11, "Busuu: Portugués B2", "Busuu", "2026-04-10", "Idiomas", ["Portugués"], None, "en", "Certificado de nivel B2 de portugués, nota A+ (100%).", "April 10 2026"),
    (12, 12, "Busuu: Portugués B1", "Busuu", "2026-08-05", "Idiomas", ["Portugués"], None, "en", "Certificado de nivel B1 de portugués, nota A+ (100%).", "August 5 2026"),
    (13, 13, "Busuu: Portugués A2", "Busuu", "2026-08-05", "Idiomas", ["Portugués"], None, "en", "Certificado de nivel A2 de portugués, nota A+ (100%).", "August 5 2026"),
    (14, 14, "Busuu: Portugués A1", "Busuu", "2026-08-05", "Idiomas", ["Portugués"], None, "en", "Certificado de nivel A1 de portugués, nota A+ (100%).", "August 5 2026"),
    (15, 15, "Busuu: Francés A2", "Busuu", "2026-08-05", "Idiomas", ["Francés"], None, "en", "Certificado de nivel A2 de francés, nota A+ (100%).", "August 5 2026"),
    (16, 16, "Busuu: Francés A1", "Busuu", "2026-08-05", "Idiomas", ["Francés"], None, "en", "Certificado de nivel A1 de francés, nota A+ (100%).", "August 5 2026"),
    (17, 17, "Busuu: Chino mandarín A1", "Busuu", "2026-08-05", "Idiomas", ["Chino mandarín"], None, "en", "Certificado de nivel A1 de chino mandarín, nota A+ (100%).", "August 5 2026"),
    (18, 18, "Busuu: Italiano A1", "Busuu", "2026-08-06", "Idiomas", ["Italiano"], None, "en", "Certificado de nivel A1 de italiano, nota A+ (100%).", "August 6 2026"),
    (19, 20, "Diploma de Inglés (3 niveles)", "Inglés Individual", "2025-08-23", "Idiomas", ["Inglés"], "52 210 2508 0206", "es", "Diploma de inglés de tres niveles (Inglés Individual, Colima); escaneado, 2 páginas.", None),
]

# Reconocimientos: (prefijo del texto del CV, título, emisor, fecha, categoría, tipo, habilidades, resumen)
RECOGNITIONS = [
    ("Preselección estatal", "Preselección estatal, Olimpiada Mexicana de Matemáticas", "Olimpiada Mexicana de Matemáticas (Colima)", "2024", "Competencias y concursos", "recognition", ["Matemáticas de olimpiada"], "Preselección estatal en 2023 y 2024."),
    ("Preselección OMMEB", "Preselección OMMEB (Educación Básica)", "Colegio Anáhuac Colima", "2024", "Competencias y concursos", "recognition", ["Matemáticas de olimpiada"], "Preselección de la Olimpiada Mexicana de Matemáticas en Educación Básica."),
    ("Resultado destacado", "Resultado destacado, 6.ª Copa Nacional de Matemáticas, Fase I", "Copa Nacional de Matemáticas", "2024", "Competencias y concursos", "recognition", ["Matemáticas de competencia"], "Resultado destacado en la Fase I."),
    ("Participante", "Participante, Concurso “Silvia Torres” de Física y Matemáticas", "Concurso “Silvia Torres” de Física y Matemáticas", "2026", "Competencias y concursos", "recognition", ["Física", "Matemáticas"], "Participación en el concurso."),
    ("Curso intensivo de Combinatoria", "Curso intensivo de Combinatoria (14 h)", "Comité Estatal de Olimpiadas de Colima", "2023", "Matemáticas y estadística", "course", ["Combinatoria"], "Curso intensivo de 14 horas."),
    ("Matemáticas de Verano", "Matemáticas de Verano: técnicas de demostración matemática (24 h)", "mateAMtica", "2023", "Matemáticas y estadística", "course", ["Demostración matemática"], "Curso de verano de 24 horas."),
    ("Taller", "Taller “Ciencia Viva” en línea (6 h)", None, "2023", "Ciencias", "course", ["Divulgación científica"], "Taller en línea de 6 horas; el CV no indica la institución."),
]


def text_source(key: str, name: str, text: str) -> Source:
    sha = hashlib.sha256(key.encode()).hexdigest()
    return Source("file", name, None, sha, "text/plain", None, text, None, None, None)


def run(md_path: Path, pdf_path: Path, root: Path) -> dict:
    cfg = load_config(root / "config.json")
    store = Store(root)
    md = md_path.read_text("utf-8")
    prov = Canned()
    counts = {"new": 0, "duplicate": 0, "needs-review": 0}

    def put(source, payload, kind, parents=()):
        prov.payload = payload
        rec = extract_certificate(source, prov, cfg, kind=kind, parents=list(parents))
        if store.has(rec["id"]):
            counts["duplicate"] += 1
            return rec
        saved = store.save(rec, source.thumb_source, source.original, source.ext)
        counts["new"] += 1
        if saved["status"] != "ok":
            counts["needs-review"] += 1
        return saved

    # 1) Filas del CV con URL (cursos, especializaciones, HackerRank, insignias)
    items = parse_cv_markdown(md)
    for it in items:
        if it.url is None:
            continue
        cat, skills = enrich(it.title, it.issuer, it.section)
        assert skills, f"sin habilidades: {it.title}"
        code = it.url.rstrip("/").rsplit("/", 1)[-1]
        plat = platform(it.url)
        summ = f"{KIND_ES[it.kind]} de {it.issuer} en {plat}."
        if it.n_courses:
            summ = f"{KIND_ES[it.kind]} de {it.n_courses} cursos de {it.issuer} en {plat}."
        src = Source("url", None, it.url, hashlib.sha256(it.url.encode()).hexdigest(),
                     "text/plain", None, it.raw, None, None, None)
        put(src, {
            "title": it.title, "issuer": it.issuer, "issue_date": it.issue_date, "expiry_date": None,
            "category": cat, "skills": skills, "credential_id": code, "verification_url": it.url,
            "language": "fr" if "Français" in it.title else "en", "summary": summ, "confidence": CONF,
        }, it.kind, [canon_id(k) for k in it.parent_keys])

    # 2) Anexos del PDF del CV
    reader = PdfReader(str(pdf_path))
    with tempfile.TemporaryDirectory() as tmp:
        for n, (a, b, title, issuer, date_, cat, skills, cred, lang, summ, date_txt) in enumerate(ANNEXES, 1):
            w = PdfWriter()
            for pg in range(a - 1, b):
                w.add_page(reader.pages[pg])
            f = Path(tmp) / f"Anexo-{n:02d}.pdf"
            with f.open("wb") as fh:
                w.write(fh)
            src = load_file(f, cfg["limits"])
            if date_txt:
                assert date_txt in " ".join(src.text.split()), f"fecha no hallada en anexo {n}: {date_txt}"
            if cred:
                assert cred in src.text or n == 12, f"credencial no hallada en anexo {n}"
            put(src, {
                "title": title, "issuer": issuer, "issue_date": date_, "expiry_date": None,
                "category": cat, "skills": skills, "credential_id": cred, "verification_url": None,
                "language": lang, "summary": summ, "confidence": CONF,
            }, "certificate")

    # 3) Olimpiadas y reconocimientos
    recs = parse_recognitions(md)
    assert len(recs) == len(RECOGNITIONS), "el CV cambió: revisa RECOGNITIONS"
    for r, (prefix, title, issuer, date_, cat, kind, skills, summ) in zip(recs, RECOGNITIONS):
        assert r.text.startswith(prefix), f"orden inesperado: {r.text!r}"
        src = text_source("cv-recognition:" + r.text, "CV-reconocimiento", r.text)
        saved = put(src, {
            "title": title, "issuer": issuer, "issue_date": date_, "expiry_date": None,
            "category": cat, "skills": skills, "credential_id": None, "verification_url": None,
            "language": "es", "summary": summ, "confidence": CONF,
        }, kind)
        if saved["status"] == "needs-review" and issuer is None:
            store.set_status(saved["id"], "ok")  # emisor desconocido: decisión humana, ver README
    # 4) Retrocompatibilidad: registros previos sin kind
    for rec in store.load_all():
        if "kind" not in rec:
            rec.update(kind="course", parents=[])
            store._write(rec)
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("markdown", type=Path)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args(argv)
    print(json.dumps(run(a.markdown, a.pdf, a.root), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
