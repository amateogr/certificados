"""Certificate record schema + normalisation of untrusted LLM output.

The model's JSON is never stored as-is: only whitelisted keys survive, every value
is sanitised/typed, and anything that cannot be grounded in the source is nulled.
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

from .sanitize import clean_text
from .webskills import provider_of

CATEGORIES = (
    "Ciencia de datos e IA",
    "Ingeniería de software",
    "Ciberseguridad",
    "Finanzas cuantitativas",
    "Matemáticas y estadística",
    "Ciencias",
    "Idiomas",
    "Diseño y multimedia",
    "Finanzas y economía",
    "Negocios",
    "Humanidades y derecho",
    "Competencias y concursos",
    "Otro",
)
KINDS = ("certificate", "course", "specialization", "professional-certificate", "badge", "recognition")
CONFIDENCE_FIELDS = ("title", "issuer", "issue_date", "expiry_date", "category", "skills")
REVIEW_FIELDS = ("title", "issuer", "issue_date")
MAX_SKILLS = 15
_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_ID = re.compile(r"^[0-9a-f]{12}$")


def is_valid_id(value: str) -> bool:
    return bool(_ID.match(value or ""))


def _partial_date(value, today: dt.date) -> tuple[str | None, str | None]:
    s = clean_text(value, 10)
    if not s:
        return None, None
    m = _DATE.match(s)
    if not m:
        return None, "unparseable date"
    y = int(m[1])
    mo = int(m[2]) if m[2] else None
    d = int(m[3]) if m[3] else None
    if y < 1990 or y > 2100 or (mo is not None and not 1 <= mo <= 12):
        return None, "date out of range"
    if d is not None:
        try:
            dt.date(y, mo, d)
        except ValueError:
            return None, "invalid calendar date"
    return s, None


def _https_url(value) -> str | None:
    s = clean_text(value, 2048)
    if not s or " " in s:
        return None
    try:
        parts = urlsplit(s)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme != "https" or not host or parts.username or parts.password or "." not in host:
        return None
    try:
        ipaddress.ip_address(host)
        return None
    except ValueError:
        pass
    return urlunsplit(("https", parts.netloc, parts.path, parts.query, ""))


def _fold(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _fold(s))


def _grounded(value: str | None, text_tokens: set[str], text_compact: str) -> bool:
    if not value:
        return True
    toks = [t for t in _tokens(value) if len(t) > 1 or t.isdigit()]
    if not toks:
        return True
    if "".join(_tokens(value)) in text_compact:
        return True
    return sum(t in text_tokens for t in toks) / len(toks) >= 0.8


def _clamp(v) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, f))


def normalize_record(
    raw: dict,
    source: dict,
    *,
    source_text: str | None = None,
    min_confidence: float = 0.7,
    today: dt.date | None = None,
    injection: bool = False,
    kind: str | None = None,
    parents: list[str] | None = None,
) -> tuple[dict, list[str]]:
    """`kind` and `parents` come only from trusted callers (never from the model's JSON)."""
    today = today or dt.date.today()
    kind = kind if kind in KINDS else "certificate"
    parent_ids = list(dict.fromkeys(p for p in (parents or []) if isinstance(p, str) and is_valid_id(p)))
    raw = raw if isinstance(raw, dict) else {}
    issues: list[str] = []

    title = clean_text(raw.get("title"), 200)
    issuer = clean_text(raw.get("issuer"), 150)

    issue_date, err = _partial_date(raw.get("issue_date"), today)
    if err:
        issues.append(f"issue_date: {err}")
    if issue_date and issue_date > today.isoformat()[: len(issue_date)]:
        issues.append("issue_date: in the future")
        issue_date = None
    expiry_date, err = _partial_date(raw.get("expiry_date"), today)
    if err:
        issues.append(f"expiry_date: {err}")
    if expiry_date and issue_date:
        n = min(len(expiry_date), len(issue_date))
        if expiry_date[:n] < issue_date[:n]:
            issues.append("expiry_date: before issue_date")
            expiry_date = None

    cat = clean_text(raw.get("category"), 60)
    by_fold = {_fold(c): c for c in CATEGORIES}
    category = by_fold.get(_fold(cat)) if cat else None
    if category is None:
        if cat:
            issues.append("category: unknown value, using 'Otro'")
        category = "Otro"

    skills: list[str] = []
    seen: set[str] = set()
    for item in raw.get("skills") if isinstance(raw.get("skills"), list) else []:
        s = clean_text(item, 60)
        if s and s.lower() not in seen:
            seen.add(s.lower())
            skills.append(s)
        if len(skills) == MAX_SKILLS:
            break

    lang = clean_text(raw.get("language"), 5)
    lang = lang.lower() if lang and re.fullmatch(r"[A-Za-z]{2}(-[A-Za-z]{2})?", lang) else None

    verification_url = _https_url(raw.get("verification_url"))
    if source.get("type") == "url" and not verification_url:
        verification_url = _https_url(source.get("url"))
    if verification_url and source_text and source.get("url") != verification_url:
        compact_text = re.sub(r"\s+", "", source_text).lower()
        if verification_url.rstrip("/").lower() not in compact_text:
            issues.append("verification_url: not present in source, dropped")
            verification_url = None

    conf_in = raw.get("confidence") if isinstance(raw.get("confidence"), dict) else {}
    confidence = {k: _clamp(conf_in[k]) for k in CONFIDENCE_FIELDS if k in conf_in}
    credential_id = clean_text(raw.get("credential_id"), 80)

    if provider_of(verification_url) == "coursera":
        # Los certificados de Coursera no caducan: su única fecha es la de emisión.
        if not issue_date and expiry_date and expiry_date <= today.isoformat()[: len(expiry_date)]:
            issue_date, expiry_date = expiry_date, None
            confidence["issue_date"] = confidence.get("expiry_date", 0.0)
        # El PDF separa letras ("...VZRA J"); la URL de verificación conserva el ID íntegro.
        slug = verification_url.rstrip("/").rsplit("/", 1)[-1]
        if credential_id and re.sub(r"\s+", "", credential_id).casefold() == slug.casefold():
            credential_id = slug

    if source_text:
        toks = set(_tokens(source_text))
        compact = "".join(_tokens(source_text))
        for name, val in (("title", title), ("issuer", issuer)):
            if not _grounded(val, toks, compact):
                issues.append(f"{name}: not found in source text")
                confidence[name] = min(confidence.get(name, 0.0), 0.3)

    if injection:
        issues.append("possible prompt injection in source")

    needs_review = injection or not title or not issuer
    for f in REVIEW_FIELDS:
        value = {"title": title, "issuer": issuer, "issue_date": issue_date}[f]
        if value is None:
            continue
        if confidence.get(f, 0.0) < min_confidence:
            issues.append(f"{f}: low confidence ({confidence.get(f, 0.0):.2f})")
            needs_review = True
    if not title:
        issues.append("title: missing")
    if not issuer:
        issues.append("issuer: missing")
    if any("not found in source" in i for i in issues):
        needs_review = True

    record = {
        "id": source["sha256"][:12],
        "title": title,
        "issuer": issuer,
        "issue_date": issue_date,
        "expiry_date": expiry_date,
        "category": category,
        "kind": kind,
        "parents": parent_ids,
        "skills": skills,
        "credential_id": credential_id,
        "verification_url": verification_url,
        "language": lang,
        "summary": clean_text(raw.get("summary"), 280),
        "confidence": confidence,
        "status": "needs-review" if needs_review else "ok",
        "issues": issues,
        "source": {
            "type": "url" if source.get("type") == "url" else "file",
            "name": clean_text(source.get("name"), 120),
            "url": _https_url(source.get("url")),
            "sha256": source["sha256"],
        },
        "thumbnail": None,
        "original": None,
        "added_at": today.isoformat(),
    }
    return record, issues
