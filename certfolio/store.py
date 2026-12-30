"""JSON-on-disk store (versioned in git) and the public index builder."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .imaging import make_thumbnail
from .curation import apply_curation
from .schema import is_valid_id
from .skillnorm import Normalizer, load_aliases
from .webskills import provider_of

ORIGINAL_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
PUBLIC_FIELDS = (
    "id", "title", "issuer", "issue_date", "expiry_date", "category", "kind", "parents", "skills", "tools",
    "credential_id", "verification_url", "language", "summary", "added_at",
)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.data = self.root / "data"
        self.certs = self.data / "certificates"

    @staticmethod
    def _check(cid: str) -> str:
        if not is_valid_id(cid):
            raise ValueError(f"invalid certificate id: {cid!r}")
        return cid

    def _path(self, cid: str) -> Path:
        return self.certs / f"{self._check(cid)}.json"

    def has(self, cid: str) -> bool:
        return self._path(cid).exists()

    def load(self, cid: str) -> dict:
        return json.loads(self._path(cid).read_text("utf-8"))

    def _write(self, record: dict) -> None:
        blob = json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        _atomic_write(self._path(record["id"]), blob.encode("utf-8"))

    def save(self, record: dict, thumb_source: bytes | None, original: bytes | None, ext: str | None) -> dict:
        rec = dict(record)
        cid = self._check(rec["id"])
        rec["thumbnail"] = rec["original"] = None
        if thumb_source:
            try:
                _atomic_write(self.data / "thumbs" / f"{cid}.webp", make_thumbnail(thumb_source))
                rec["thumbnail"] = f"thumbs/{cid}.webp"
            except ValueError:
                pass
        if original and ext and ext.lower() in ORIGINAL_EXTS:
            _atomic_write(self.data / "originals" / f"{cid}{ext.lower()}", original)
            rec["original"] = f"originals/{cid}{ext.lower()}"
        self._write(rec)
        return rec

    def set_status(self, cid: str, status: str) -> None:
        if status not in ("ok", "needs-review"):
            raise ValueError("invalid status")
        rec = self.load(cid)
        rec["status"] = status
        self._write(rec)

    def load_all(self) -> list[dict]:
        if not self.certs.exists():
            return []
        return [json.loads(p.read_text("utf-8")) for p in sorted(self.certs.glob("*.json"))]

    def validate_all(self) -> list[str]:
        errors = []
        required = {"id", "title", "issuer", "status", "category", "skills", "source"}
        for p in sorted(self.certs.glob("*.json")) if self.certs.exists() else []:
            try:
                rec = json.loads(p.read_text("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                errors.append(f"{p.name}: invalid JSON")
                continue
            if not isinstance(rec, dict) or not required <= rec.keys():
                errors.append(f"{p.name}: missing required keys")
            elif rec["id"] != p.stem or not is_valid_id(p.stem):
                errors.append(f"{p.name}: id does not match filename")
            elif rec["status"] not in ("ok", "needs-review"):
                errors.append(f"{p.name}: invalid status")
        return errors

    def build_index(self, out, publish_originals: bool, site_meta: dict, demo: bool, curation: dict | None = None) -> dict:
        out = Path(out)
        for sub in ("thumbs", "files"):
            shutil.rmtree(out / "assets" / sub, ignore_errors=True)
        items = []
        records = self.load_all()
        if curation:
            records, _ = apply_curation(records, curation)
        # Coursera/edX publican su lista oficial de habilidades: las deducidas por el modelo desde la imagen
        # no se publican nunca (siguen guardadas en el registro, sin tocar).
        records = [
            {**r, "skills": [], "tools": []} if provider_of(r.get("verification_url")) and not r.get("skills_source") else r
            for r in records
        ]
        for rec in records:
            if rec.get("status") != "ok":
                continue
            item = {k: rec.get(k) for k in PUBLIC_FIELDS}
            item["kind"] = item["kind"] or "certificate"  # legacy records predate these fields
            item["parents"] = item["parents"] or []
            item["thumbnail"] = item["original"] = None
            if rec.get("thumbnail"):
                src = self.data / rec["thumbnail"]
                if src.exists():
                    dst = out / "assets" / "thumbs" / f"{rec['id']}.webp"
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)
                    item["thumbnail"] = f"assets/thumbs/{rec['id']}.webp"
            if publish_originals and rec.get("original"):
                src = self.data / rec["original"]
                if src.exists():
                    dst = out / "assets" / "files" / f"{rec['id']}{src.suffix}"
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)
                    item["original"] = f"assets/files/{rec['id']}{src.suffix}"
            items.append(item)
        norm = Normalizer(load_aliases(self.data / "skill_aliases.json"), [i["skills"] or [] for i in items] + [i["tools"] or [] for i in items])
        for it in items:
            it["skills"] = norm.many(it["skills"])
            it["tools"] = norm.many(it["tools"])
        published = {i["id"] for i in items}
        for it in items:  # un curso nunca se oculta porque su programa no esté publicado
            it["parents"] = [p for p in it["parents"] if p in published]
        items.sort(key=lambda i: i["id"])
        items.sort(key=lambda i: i["issue_date"] or "", reverse=True)
        items.sort(key=lambda i: i["issue_date"] is None)
        index = {"meta": {"count": len(items), "demo": demo, "site": site_meta}, "items": items}
        _atomic_write(out / "data" / "certificates.json",
                      (json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        return index
