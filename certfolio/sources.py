"""Load certificates from local files or URLs into a uniform, validated Source."""
from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag

from pypdf import PdfReader

from .imaging import to_llm_jpeg
from .netguard import safe_fetch

EXT_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
MIN_TEXT_FOR_NO_OCR = 80


class SourceError(ValueError):
    pass


@dataclass
class Source:
    kind: str  # "file" | "url"
    name: str | None
    url: str | None
    sha256: str
    mime: str
    ext: str | None
    text: str
    image: bytes | None  # JPEG for the vision model
    thumb_source: bytes | None  # PNG/JPEG/WEBP to derive the thumbnail from
    original: bytes | None


def sniff_mime(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


# ---------- PDF ----------

def _render_first_page(data: bytes) -> bytes | None:
    exe = shutil.which("pdftoppm")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.pdf"
        src.write_bytes(data)
        try:
            subprocess.run(
                [exe, "-png", "-r", "110", "-f", "1", "-l", "1", "-singlefile", str(src), str(Path(tmp) / "page")],
                check=True, capture_output=True, timeout=30,
            )
            return (Path(tmp) / "page.png").read_bytes()
        except (subprocess.SubprocessError, OSError):
            return None


def _read_pdf(data: bytes, cfg: dict) -> tuple[str, bytes | None, bytes | None]:
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise SourceError("encrypted PDFs are not supported")
        chunks: list[str] = []
        links: list[str] = []
        for page in reader.pages[: cfg["max_pdf_pages"]]:
            try:
                chunks.append(page.extract_text() or "")
            except Exception:
                chunks.append("")
            for annot in page.get("/Annots") or []:
                try:
                    action = annot.get_object().get("/A")
                    uri = action.get_object().get("/URI") if action else None
                    if isinstance(uri, str) and uri.startswith("https://"):
                        links.append(uri)
                except Exception:
                    continue
    except SourceError:
        raise
    except Exception as exc:
        raise SourceError(f"unreadable PDF: {type(exc).__name__}") from exc
    text = "\n".join(chunks).strip()
    if links:
        text += "\nLINKS: " + " ".join(dict.fromkeys(links))
    text = text[: cfg["max_text_chars"]]
    rendered = _render_first_page(data)
    image = None
    if len(text.strip()) < MIN_TEXT_FOR_NO_OCR and rendered:
        try:
            image = to_llm_jpeg(rendered)
        except ValueError:
            image = None
    return text, image, rendered


# ---------- HTML ----------

class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta: list[str] = []
        self.jsonld: list[str] = []
        self.body: list[str] = []
        self._skip = 0
        self._in_title = False
        self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key in {"og:title", "og:description", "description", "twitter:title", "twitter:description"} and a.get("content"):
                self.meta.append(a["content"])
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_ld = True
        if tag in self.SKIP and tag != "head" and not self._in_ld:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script":
            self._in_ld = False
        if tag in self.SKIP and tag != "head" and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._in_ld:
            self.jsonld.append(data)
        elif not self._skip and data.strip():
            self.body.append(data.strip())


def extract_html_text(html: str, max_chars: int) -> str:
    p = _TextExtractor()
    p.feed(html)
    p.close()
    parts = []
    if p.title.strip():
        parts.append(f"TITLE: {' '.join(p.title.split())}")
    parts += [f"META: {' '.join(m.split())}" for m in p.meta]
    if p.jsonld:
        parts.append("JSONLD: " + " ".join("".join(p.jsonld).split())[:4000])
    parts.append("BODY: " + " ".join(p.body))
    return "\n".join(parts)[:max_chars]


# ---------- public loaders ----------

def load_file(path, cfg: dict) -> Source:
    p = Path(path)
    ext = p.suffix.lower()
    expected = EXT_MIME.get(ext)
    if not expected:
        raise SourceError(f"unsupported file type: {ext or 'no extension'}")
    if p.is_symlink() or not p.is_file():
        raise SourceError("not a regular file")
    if p.stat().st_size > cfg["max_file_bytes"]:
        raise SourceError("file too large")
    data = p.read_bytes()
    mime = sniff_mime(data)
    if mime != expected:
        raise SourceError("file content does not match its extension")
    sha = hashlib.sha256(data).hexdigest()
    if mime == "application/pdf":
        text, image, thumb = _read_pdf(data, cfg)
    else:
        try:
            image = to_llm_jpeg(data)
        except ValueError as exc:
            raise SourceError(str(exc)) from exc
        text, thumb = "", data
    return Source("file", p.name, None, sha, mime, ext, text, image, thumb, data)


def load_url(url: str, cfg: dict, allowlist, fetch=safe_fetch) -> Source:
    canon = urldefrag(url.strip())[0]
    res = fetch(canon, allowlist=allowlist, max_bytes=cfg["max_page_bytes"],
                allowed_types=("text/html", "application/pdf"))
    sha = hashlib.sha256(canon.encode()).hexdigest()
    if res.content_type == "application/pdf":
        if sniff_mime(res.body) != "application/pdf":
            raise SourceError("response is not a PDF")
        text, image, thumb = _read_pdf(res.body, cfg)
        return Source("url", None, canon, sha, "application/pdf", None, text, image, thumb, None)
    html = res.body.decode("utf-8", errors="replace")
    text = extract_html_text(html, cfg["max_text_chars"])
    return Source("url", None, canon, sha, "text/html", None, text, None, None, None)
