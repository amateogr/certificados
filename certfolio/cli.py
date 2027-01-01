"""Command line entry point used by the GitHub Actions pipeline."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from .config import load_config
from .curation import _fold, apply_curation, cred_match, load_curation
from .extract import ExtractionError, extract_certificate
from .llm import LLMError, make_provider
from .netguard import FetchError, UnsafeURL, safe_fetch
from .sanitize import clean_text
from .sources import SourceError, load_file, load_url
from .enrich import make_fetch, run_enrich
from .store import Store
from .webskills import parse_pasted

MAX_ISSUE_URLS = 5
_URL = re.compile(r"https://[^\s<>\"'\])]+")
EXPECTED_ERRORS = (SourceError, ExtractionError, LLMError, UnsafeURL, FetchError)


def extract_urls(body: str) -> list[str]:
    seen: dict[str, None] = {}
    for m in _URL.findall(body or ""):
        seen.setdefault(m.rstrip(".,;:!?"), None)
    return list(seen)[:MAX_ISSUE_URLS]


MIN_CREDENTIAL_LEN = 6
FILE_PRIORITY_FIELDS = ("title", "issuer", "issue_date", "expiry_date", "category", "skills", "credential_id",
                        "verification_url", "language", "summary")


class Pipeline:
    def __init__(self, root: Path, cfg: dict, env: dict, provider_factory, fetch):
        self.root, self.cfg, self.env = root, cfg, env
        self.store = Store(root)
        self._factory, self._provider = provider_factory, None
        self.fetch = fetch or safe_fetch

    @property
    def provider(self):
        if self._provider is None:
            self._provider = self._factory(self.cfg["llm"], self.env)
        return self._provider

    def ingest(self, source, label: str) -> dict:
        cid = source.sha256[:12]
        if self.store.has(cid):
            prev = self.store.load(cid)
            return {"source": label, "status": "duplicate", "id": cid, "title": prev.get("title"),
                    "issuer": prev.get("issuer"), "issues": prev.get("issues") or [],
                    "published": prev.get("status") == "ok"}
        record = extract_certificate(source, self.provider, self.cfg)
        match = self._find_match(record)
        if match is not None:
            if match.get("thumbnail") or not (source.thumb_source or source.original):
                return {"source": label, "status": "duplicate", "id": match["id"], "title": match.get("title"),
                        "issuer": match.get("issuer"), "issues": match.get("issues") or [],
                        "published": match.get("status") == "ok"}
            merged = dict(match)
            if record.get("status") == "ok":  # el archivo manda; si su lectura no es fiable, se conservan los datos previos
                for key in FILE_PRIORITY_FIELDS:
                    if key == "skills" and match.get("skills_source"):
                        continue  # las habilidades oficiales (web/manual) nunca se sustituyen por las de la imagen
                    if record.get(key) not in (None, "", []):
                        merged[key] = record[key]
                merged["confidence"] = {**match.get("confidence", {}), **record.get("confidence", {})}
            kept = self.store.save(merged, source.thumb_source, source.original, source.ext)
            self.enrich_one(kept["id"])
            return {"source": label, "status": "merged", "id": kept["id"], "title": kept["title"],
                    "issuer": kept["issuer"], "issues": []}
        saved = self.store.save(record, source.thumb_source, source.original, source.ext)
        self.enrich_one(cid)
        saved = self.store.load(cid)
        return {"source": label, "status": saved["status"], "id": cid, "title": saved["title"],
                "issuer": saved["issuer"], "issues": saved["issues"]}

    def pasted(self) -> dict:
        try:
            return parse_pasted((self.store.data / "skills_paste.txt").read_text("utf-8"))
        except OSError:
            return {}

    def web_fetch(self):
        return make_fetch(self.cfg["url_allowlist"], fetch=self.fetch)

    def enrich_one(self, cid: str) -> None:
        """Habilidades oficiales para un registro recién guardado; cualquier fallo se ignora (queda lo de la imagen)."""
        try:
            pause = float(self.cfg.get("enrich_pause_seconds", 0))
            last = getattr(self, "_last_enrich", None)
            if last is not None and pause:
                time.sleep(max(0.0, pause - (time.monotonic() - last)))
            run_enrich(self.store, self.web_fetch(), self.pasted(), apply=True, only=cid)
            self._last_enrich = time.monotonic()
        except Exception:  # noqa: BLE001 - nunca romper la ingesta por esto
            pass

    def _find_match(self, record: dict) -> dict | None:
        """Registro existente equivalente: mismo ID de credencial (tolerante a OCR) o, si el
        existente aún no tiene archivo, mismo título y emisor."""
        records = self.store.load_all()
        cred = record.get("credential_id")
        for rec in records:
            if cred_match(cred, rec.get("credential_id")):
                return rec
        title, issuer = _fold(record.get("title")), _fold(record.get("issuer"))
        if not title or not issuer:
            return None
        for rec in records:
            if rec.get("thumbnail") or rec.get("original"):
                continue
            if _fold(rec.get("title")) == title and _fold(rec.get("issuer")) == issuer:
                return rec
        return None

    def guarded(self, label: str, fn) -> dict:
        try:
            return fn()
        except EXPECTED_ERRORS as exc:
            return {"source": label, "status": "failed", "id": None, "title": None, "issuer": None,
                    "issues": [], "message": clean_text(str(exc), 300) or "error"}
        except Exception as exc:  # never let one bad input stop the batch
            return {"source": label, "status": "failed", "id": None, "title": None, "issuer": None,
                    "issues": [], "message": f"unexpected error: {type(exc).__name__}"}


def _comment(results: list[dict]) -> str:
    if not results:
        return "No encontré enlaces https válidos en este issue. Pega la URL pública del certificado."
    lines = ["Resultado del procesamiento automático:\n"]
    for r in results:
        who = f"**{r['title']}** — {r['issuer']}" if r.get("title") else f"`{r['source']}`"
        if r["status"] == "ok":
            lines.append(f"- ✅ {who} (se publicará en el sitio)")
        elif r["status"] == "needs-review":
            why = "; ".join(r["issues"][:3]) or "confianza baja"
            lines.append(f"- ⚠️ {who} guardado pero **sin publicar**: {why}. "
                         f"Revisa `data/certificates/{r['id']}.json` y ejecuta `python -m certfolio approve {r['id']}`.")
        elif r["status"] == "merged":
            lines.append(f"- 🔗 {who}: archivo adjuntado a la credencial que ya existía.")
        elif r["status"] == "duplicate" and not r.get("published", True):
            why = "; ".join(r["issues"][:3]) or "en revisión"
            lines.append(f"- ⚠️ {who} ya estaba registrado pero **sin publicar**: {why}. "
                         f"Corrige `data/certificates/{r['id']}.json` y ejecuta `python -m certfolio approve {r['id']}`.")
        elif r["status"] == "duplicate":
            lines.append(f"- ♻️ {who} ya estaba registrado.")
        else:
            lines.append(f"- ❌ `{r['source']}`: {r.get('message', 'error')}")
    return "\n".join(lines)


def _write_outputs(root: Path, args, results: list[dict]) -> None:
    if getattr(args, "report", None):
        (root / args.report).write_text(json.dumps({"results": results}, ensure_ascii=False, indent=2), "utf-8")
    if getattr(args, "comment_file", None):
        (root / args.comment_file).write_text(_comment(results), "utf-8")


def _announce(env, results: list[dict]) -> None:
    """Sin issue no hay comentario: el resultado de inbox/ va al log y al resumen de la ejecución en Actions."""
    if not results:
        return
    text = _comment(results)
    print(text)
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def cmd_ingest_inbox(p: Pipeline, args) -> int:
    inbox = p.root / "inbox"
    failed_dir = inbox / "failed"
    results = []
    files = sorted(f for f in inbox.iterdir() if not f.name.startswith(".") and f.name.lower() != "readme.md"
                   and (f.is_file() or f.is_symlink())) if inbox.exists() else []
    if files:
        p.provider  # fail fast on missing credentials, before any file is touched
    for f in files:
        res = p.guarded(f.name, lambda f=f: p.ingest(load_file(f, p.cfg["limits"]), f.name))
        results.append(res)
        if res["status"] == "failed":
            failed_dir.mkdir(exist_ok=True)
            note = failed_dir / (f.name + ".error.txt")
            note.write_text(res.get("message", "error") + "\n", "utf-8")
            shutil.move(str(f), failed_dir / f.name) if not f.is_symlink() else f.unlink()
        else:
            f.unlink()
    _write_outputs(p.root, args, results)
    _announce(p.env, results)
    return 0


def _ingest_urls(p: Pipeline, urls: list[str]) -> list[dict]:
    if urls:
        p.provider  # fail fast on missing credentials
    return [
        p.guarded(u, lambda u=u: p.ingest(load_url(u, p.cfg["limits"], p.cfg["url_allowlist"], fetch=p.fetch), u))
        for u in urls
    ]


def cmd_ingest_url(p: Pipeline, args) -> int:
    _write_outputs(p.root, args, _ingest_urls(p, args.urls))
    return 0


def cmd_ingest_issue(p: Pipeline, args) -> int:
    body = p.env.get(args.body_env, "")
    _write_outputs(p.root, args, _ingest_urls(p, extract_urls(body)))
    return 0


def cmd_build(p: Pipeline, args) -> int:
    site = p.root / "site"
    if not site.is_dir():
        print("error: site/ directory not found", file=sys.stderr)
        return 2
    out = (p.root / args.out).resolve()
    if out in (p.root.resolve(), site.resolve()) or p.root.resolve() in out.parents and out.name in ("data", "inbox", "certfolio"):
        print("error: refusing to build into a source directory", file=sys.stderr)
        return 2
    shutil.copytree(site, out, dirs_exist_ok=True)
    store = Store(Path(args.data_root) if args.data_root else p.root)
    try:
        cur = load_curation(store.data / "curation.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    index = store.build_index(out, p.cfg["publish_originals"], p.cfg["site"], demo=args.demo, curation=cur)
    from .curation import apply_curation
    for w in apply_curation(store.load_all(), cur)[1]:
        print(f"warning: curation: {w}", file=sys.stderr)
    print(f"built {index['meta']['count']} certificate(s) into {out}")
    return 0


def _enrich_line(r: dict) -> str:
    extra = f" ({r['before']} -> {r['after']})" if r["after"] is not None else ""
    note = f"  {r['message']}" if r["message"] else ""
    return f"{r['status']:<11} {r['id']}  {r['title'] or '-'}{extra}{note}"


def cmd_enrich_skills(p: Pipeline, args) -> int:
    def live(r):  # progreso en vivo: si la terminal se cierra, lo ya hecho queda escrito y visible
        print(_enrich_line(r), flush=True)

    results = run_enrich(p.store, p.web_fetch(), p.pasted(), apply=args.apply, only=args.only,
                         pause=float(p.cfg.get("enrich_pause_seconds", 0)), debug_dir=args.debug_dir,
                         pending=args.pending, progress=live)
    derived = [r for r in results if r["status"] == "derived"]
    if derived:
        print("-- especializaciones sin lista propia (unión de las habilidades oficiales de sus cursos):")
        for r in derived:
            print(_enrich_line(r))
    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"{len(results)} registro(s): " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
          + ("" if args.apply else "  (simulación; usa --apply)"))
    if args.report:
        (p.root / args.report).write_text(json.dumps({"results": results}, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return 0


def cmd_approve(p: Pipeline, args) -> int:
    try:
        p.store.set_status(args.id, "ok")
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"approved {args.id}")
    return 0


def cmd_list(p: Pipeline, args) -> int:
    for r in p.store.load_all():
        print(f"{r['id']}  {r['status']:<12} {r.get('issuer') or '-':<30} {r.get('title') or '-'}")
    return 0


def cmd_validate(p: Pipeline, args) -> int:
    errors = p.store.validate_all()
    try:
        _, warns = apply_curation(p.store.load_all(), load_curation(p.store.data / "curation.json"))
        for w in warns:
            print(f"warning: curation: {w}", file=sys.stderr)
    except ValueError as exc:
        errors.append(f"curation.json: {exc}")
    for e in errors:
        print(e, file=sys.stderr)
    return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="certfolio")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def outputs(sp):
        sp.add_argument("--report")
        sp.add_argument("--comment-file")

    outputs(sub.add_parser("ingest-inbox"))
    sp = sub.add_parser("ingest-url")
    sp.add_argument("urls", nargs="+")
    outputs(sp)
    sp = sub.add_parser("ingest-issue")
    sp.add_argument("--body-env", default="ISSUE_BODY")
    outputs(sp)
    sp = sub.add_parser("build")
    sp.add_argument("--out", default="public")
    sp.add_argument("--data-root")
    sp.add_argument("--demo", action="store_true")
    sp = sub.add_parser("enrich-skills")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--only")
    sp.add_argument("--debug-dir")
    sp.add_argument("--pending", action="store_true")
    sp.add_argument("--report")
    sp = sub.add_parser("approve")
    sp.add_argument("id")
    sub.add_parser("list")
    sub.add_parser("validate")
    return ap


COMMANDS = {
    "ingest-inbox": cmd_ingest_inbox, "ingest-url": cmd_ingest_url, "ingest-issue": cmd_ingest_issue,
    "build": cmd_build, "enrich-skills": cmd_enrich_skills, "approve": cmd_approve, "list": cmd_list, "validate": cmd_validate,
}


def main(argv=None, *, env=None, provider_factory=None, fetch=None, root=None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(root or os.getcwd())
    env = os.environ if env is None else env
    cfg = load_config(root / "config.json")
    pipe = Pipeline(root, cfg, env, provider_factory or (lambda c, e: make_provider(c, e)), fetch)
    try:
        return COMMANDS[args.cmd](pipe, args)
    except LLMError as exc:  # configuration problem (e.g. missing token): abort the whole run
        print(f"error: {exc}", file=sys.stderr)
        return 1
