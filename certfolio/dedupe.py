"""Fusiona duplicados ya guardados (registro de archivo + registro de URL del CV)."""
from __future__ import annotations

from pathlib import Path

from .curation import _fold, cred_match
from .store import Store

FILE_FIELDS = ("title", "issuer", "issue_date", "expiry_date", "category", "skills", "credential_id",
               "verification_url", "language", "summary")


def _has_file(r: dict) -> bool:
    return bool(r.get("thumbnail") or r.get("original"))


def _same(a: dict, b: dict) -> bool:
    if cred_match(a.get("credential_id"), b.get("credential_id")):
        return True
    ta, tb, ia, ib = (_fold(a.get("title")), _fold(b.get("title")), _fold(a.get("issuer")), _fold(b.get("issuer")))
    return bool(ta and ia and ta == tb and ia == ib)


def find_pairs(records: list[dict]) -> list[tuple[dict, dict]]:
    """(keeper sin archivo, registro con archivo). Cada registro participa una sola vez."""
    keepers = [r for r in records if not _has_file(r)]
    files = [r for r in records if _has_file(r)]
    used, pairs = set(), []
    for f in sorted(files, key=lambda r: r["id"]):
        hits = [k for k in keepers if k["id"] not in used and _same(k, f)]
        if len(hits) == 1:
            used.add(hits[0]["id"])
            pairs.append((hits[0], f))
    return pairs


def merge_pair(store: Store, keeper: dict, dup: dict) -> dict:
    merged = dict(keeper)
    if dup.get("status") == "ok":
        for k in FILE_FIELDS:
            if k == "skills" and keeper.get("skills_source"):
                continue
            if dup.get(k) not in (None, "", []):
                merged[k] = dup[k]
        merged["confidence"] = {**keeper.get("confidence", {}), **dup.get("confidence", {})}
    for field, folder in (("thumbnail", "thumbs"), ("original", "originals")):
        rel = dup.get(field)
        merged[field] = None
        if rel:
            src = store.data / rel
            if src.is_file():
                dst = store.data / folder / f"{keeper['id']}{src.suffix}"
                dst.parent.mkdir(parents=True, exist_ok=True)
                src.replace(dst)
                merged[field] = f"{folder}/{dst.name}"
    store._write(merged)
    store._path(dup["id"]).unlink()
    return merged


def run(root, apply: bool = False) -> list[tuple[str, str, str]]:
    store = Store(Path(root))
    out = []
    for keeper, dup in find_pairs(store.load_all()):
        out.append((keeper["id"], dup["id"], keeper.get("title") or ""))
        if apply:
            merge_pair(store, keeper, dup)
    return out
