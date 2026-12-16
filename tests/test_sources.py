import hashlib

import pypdf
import pytest
from conftest import make_blank_pdf, make_pdf, make_png

from certfolio.netguard import FetchResult
from certfolio.sources import SourceError, extract_html_text, load_file, load_url

CFG = {"max_file_bytes": 2_000_000, "max_page_bytes": 500_000, "max_text_chars": 12000, "max_pdf_pages": 5}


def write(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_text_pdf_yields_text_hash_and_thumbnail(tmp_path):
    data = make_pdf()
    s = load_file(write(tmp_path, "c.pdf", data), CFG)
    assert s.kind == "file" and s.mime == "application/pdf" and s.ext == ".pdf"
    assert "Machine Learning Specialization" in s.text
    assert s.sha256 == hashlib.sha256(data).hexdigest()
    assert s.image is None
    assert s.thumb_source and s.thumb_source[:4] == b"\x89PNG"
    assert s.original == data


def test_pdf_link_annotations_are_part_of_text(tmp_path):
    s = load_file(write(tmp_path, "c.pdf", make_pdf(link="https://www.credly.com/badges/abc")), CFG)
    assert "https://www.credly.com/badges/abc" in s.text


def test_blank_scanned_pdf_falls_back_to_rendered_image(tmp_path):
    s = load_file(write(tmp_path, "scan.pdf", make_blank_pdf()), CFG)
    assert s.text.strip() == ""
    assert s.image and s.image[:2] == b"\xff\xd8"


def test_png_becomes_llm_jpeg_and_thumbnail(tmp_path):
    s = load_file(write(tmp_path, "c.png", make_png((3000, 2000))), CFG)
    assert s.mime == "image/png" and s.text == ""
    assert s.image[:2] == b"\xff\xd8"
    assert s.thumb_source


def test_extension_must_match_magic_bytes(tmp_path):
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "evil.pdf", b"<html>not a pdf</html>"), CFG)
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "evil.png", make_pdf()), CFG)


def test_unsupported_extension_rejected(tmp_path):
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "run.exe", b"MZ"), CFG)
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "noext", make_png()), CFG)


def test_oversized_file_rejected(tmp_path):
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "big.png", make_png()), {**CFG, "max_file_bytes": 100})


def test_encrypted_pdf_rejected(tmp_path):
    r = pypdf.PdfReader(__import__("io").BytesIO(make_pdf()))
    w = pypdf.PdfWriter()
    w.append(r)
    w.encrypt("secret")
    import io

    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "enc.pdf", buf.getvalue()), CFG)


def test_corrupt_image_rejected(tmp_path):
    with pytest.raises(SourceError):
        load_file(write(tmp_path, "bad.png", b"\x89PNG\r\n\x1a\n" + b"garbage"), CFG)


def test_html_text_extraction_skips_scripts_and_keeps_metadata():
    html = """<html><head><title>Badge: ML Specialist</title>
    <meta property="og:description" content="Issued by Acme Instituto">
    <script type="application/ld+json">{"name": "ML Specialist", "issuer": "Acme"}</script>
    <style>.x{color:red}</style></head>
    <body><script>alert('ignored')</script><h1>Earned by Ana</h1><noscript>no</noscript></body></html>"""
    t = extract_html_text(html, 12000)
    assert "Badge: ML Specialist" in t and "Issued by Acme Instituto" in t
    assert "ML Specialist" in t and "Earned by Ana" in t
    assert "alert" not in t and "color:red" not in t and "no\n" not in t


def test_html_text_is_truncated():
    assert len(extract_html_text("<body>" + "word " * 20000 + "</body>", 500)) <= 500


def test_load_url_html_hashes_canonical_url():
    calls = []

    def fetch(url, **kw):
        calls.append(url)
        return FetchResult(url=url, content_type="text/html", body=b"<title>Badge</title><body>Acme issued this</body>")

    a = load_url("https://www.credly.com/badges/abc", CFG, ["credly.com"], fetch=fetch)
    b = load_url("https://www.credly.com/badges/abc#frag", CFG, ["credly.com"], fetch=fetch)
    assert a.kind == "url" and a.url == "https://www.credly.com/badges/abc"
    assert "Acme issued this" in a.text
    assert a.sha256 == b.sha256 == hashlib.sha256(b"https://www.credly.com/badges/abc").hexdigest()
    assert a.original is None


def test_load_url_pdf_is_parsed_as_pdf():
    data = make_pdf()

    def fetch(url, **kw):
        return FetchResult(url=url, content_type="application/pdf", body=data)

    s = load_url("https://www.coursera.org/verify/x", CFG, ["coursera.org"], fetch=fetch)
    assert "Machine Learning Specialization" in s.text and s.kind == "url"
