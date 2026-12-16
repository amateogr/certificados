from __future__ import annotations

import datetime as dt

from .llm import SYSTEM_PROMPT, LLMError, build_user_prompt, parse_model_json
from .sanitize import looks_like_injection
from .schema import normalize_record
from .sources import Source


class ExtractionError(RuntimeError):
    pass


def extract_certificate(source: Source, provider, cfg: dict, *, today: dt.date | None = None,
                        kind: str | None = None, parents: list[str] | None = None) -> dict:
    text = (source.text or "").strip()
    if not text and not source.image:
        raise ExtractionError("no readable text or image in source")
    injection = looks_like_injection(text)
    user = build_user_prompt(text, has_image=bool(source.image))
    try:
        raw = parse_model_json(provider.complete(SYSTEM_PROMPT, user, source.image))
    except LLMError as exc:
        raise ExtractionError(str(exc)) from exc
    meta = {"type": source.kind, "name": source.name, "url": source.url, "sha256": source.sha256}
    record, _ = normalize_record(
        raw, meta, source_text=text or None, min_confidence=cfg.get("min_confidence", 0.7),
        today=today, injection=injection, kind=kind, parents=parents,
    )
    return record
