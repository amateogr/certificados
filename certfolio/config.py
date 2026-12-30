from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS = {
    "site": {
        "title": "Mis certificados",
        "subtitle": "Formación, cursos y credenciales verificables",
        "owner": "",
        "github": "",
        "linkedin": "",
    },
    "llm": {"provider": "github-models", "model": "openai/gpt-4.1-mini", "gemini_model": "gemini-2.5-flash"},
    "limits": {
        "max_file_bytes": 10 * 1024 * 1024,
        "max_page_bytes": 2 * 1024 * 1024,
        "max_text_chars": 12000,
        "max_pdf_pages": 5,
    },
    "min_confidence": 0.7,
    "publish_originals": False,
    "enrich_pause_seconds": 3,
    "url_allowlist": [
        "coursera.org", "edx.org", "credly.com", "credential.net", "accredible.com", "badgr.com",
        "hackerrank.com", "leetcode.com", "kaggle.com", "datacamp.com", "udemy.com", "freecodecamp.org",
        "linkedin.com", "github.com", "google.com", "microsoft.com", "amazon.com", "cisco.com",
        "netacad.com", "tryhackme.com", "hackthebox.com", "deeplearning.ai", "skilljar.com",
        "harvard.edu", "mit.edu", "stanford.edu", "cs50.io", "udacity.com", "oracle.com", "ibm.com",
    ],
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path) -> dict:
    p = Path(path)
    user = json.loads(p.read_text("utf-8")) if p.exists() else {}
    cfg = _merge(DEFAULTS, user)
    mc = cfg["min_confidence"]
    if not isinstance(mc, (int, float)) or isinstance(mc, bool) or not 0 <= mc <= 1:
        raise ValueError("min_confidence must be a number in [0, 1]")
    allow = []
    for d in cfg["url_allowlist"]:
        d = str(d).strip().lower()
        if not d or "/" in d or ":" in d or " " in d:
            raise ValueError(f"invalid url_allowlist entry: {d!r}")
        allow.append(d)
    cfg["url_allowlist"] = allow
    return cfg
