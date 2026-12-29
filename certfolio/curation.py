"""Curación manual del dueño del repo: `data/curation.json`.

Permite, sin tocar cada registro: (1) agrupar cursos bajo su especialización / certificado
profesional, (2) completar el emisor de un programa y publicarlo, (3) aprobar registros en revisión.
Se aplica al construir el sitio (no muta los registros en disco). Referencias: id de 12 hex,
título (sin distinguir mayúsculas/acentos) o ID de credencial. Lo que no se resuelve da un aviso.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .sanitize import clean_text
from .schema import _fold, is_valid_id

PROGRAM_KINDS = ("specialization", "professional-certificate")
MAX_REF, MAX_COURSES, MIN_CRED = 200, 300, 6


def _norm_cred(value) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower()).replace("o", "0")


def cred_match(a, b) -> bool:
    """Mismo ID de credencial pese a confusiones típicas de lectura (O/0, prefijos de más, mayúsculas)."""
    na, nb = _norm_cred(a), _norm_cred(b)
    if len(na) < MIN_CRED or len(nb) < MIN_CRED:
        return False
    if na == nb:
        return True
    short, long_ = sorted((na, nb), key=len)
    return len(short) >= 10 and short in long_


def load_curation(path) -> dict:
    path = Path(path)
    empty = {"programs": [], "approve": []}
    if not path.exists():
        return empty
    try:
        raw = json.loads(path.read_text("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path.name}: JSON no válido ({exc})") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"{path.name}: se esperaba un objeto")

    def refs(seq, limit):
        return [s.strip() for s in (seq if isinstance(seq, list) else [])
                if isinstance(s, str) and s.strip() and len(s) <= MAX_REF][:limit]

    programs = []
    for p in raw.get("programs") if isinstance(raw.get("programs"), list) else []:
        if not isinstance(p, dict):
            continue
        ref = p.get("id") if isinstance(p.get("id"), str) else p.get("title")
        if not isinstance(ref, str) or not ref.strip() or len(ref) > MAX_REF:
            continue
        programs.append({
            "ref": ref.strip(),
            "kind": p.get("kind") if p.get("kind") in PROGRAM_KINDS else None,
            "issuer": clean_text(p.get("issuer"), 120) if isinstance(p.get("issuer"), str) else None,
            "publish": p.get("publish") is True,
            "courses": refs(p.get("courses"), MAX_COURSES),
        })
    return {"programs": programs, "approve": refs(raw.get("approve"), 500)}


def _resolve(ref: str, records: list[dict], warns: list[str]):
    if is_valid_id(ref):
        hit = [r for r in records if r["id"] == ref]
    else:
        key = _fold(ref)
        hit = [r for r in records if r.get("title") and _fold(r["title"]) == key]
        if not hit:
            hit = [r for r in records if cred_match(ref, r.get("credential_id"))]
    if len(hit) > 1:
        warns.append(f"referencia ambigua (varios registros): {ref!r}; usa el id de 12 caracteres")
        return None
    if not hit:
        warns.append(f"referencia sin resolver: {ref!r}")
        return None
    return hit[0]


def apply_curation(records: list[dict], cur: dict) -> tuple[list[dict], list[str]]:
    out = [{**r, "parents": list(r.get("parents") or [])} for r in records]
    warns: list[str] = []
    for ref in cur.get("approve", []):
        hit = _resolve(ref, out, warns)
        if hit:
            hit["status"] = "ok"
    for prog in cur.get("programs", []):
        parent = _resolve(prog.get("ref") or prog.get("id") or prog.get("title") or "", out, warns)
        if not parent:
            continue
        if prog.get("kind") in PROGRAM_KINDS:
            parent["kind"] = prog["kind"]
        if prog.get("issuer") and not parent.get("issuer"):
            parent["issuer"] = prog["issuer"]
        if prog.get("publish") is True:
            parent["status"] = "ok"
        for cref in prog.get("courses", []):
            child = _resolve(cref, out, warns)
            if child and child["id"] != parent["id"] and parent["id"] not in child["parents"]:
                child["parents"].append(parent["id"])
    return out, warns
