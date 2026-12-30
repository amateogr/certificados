import json

import pytest
from conftest import make_png

from certfolio.store import Store

PUBLIC_KEYS_FORBIDDEN = {"confidence", "issues", "source"}


def record(i="aaaaaaaaaaaa", **kw):
    r = {
        "id": i, "title": f"T{i[:2]}", "issuer": "Acme", "issue_date": "2025-03-02", "expiry_date": None,
        "category": "Otro", "skills": ["Python"], "credential_id": None, "verification_url": None,
        "language": "es", "summary": None, "confidence": {"title": 0.9}, "status": "ok", "issues": [],
        "source": {"type": "file", "name": "a.pdf", "url": None, "sha256": i * 5 + "abcd"},
        "thumbnail": None, "original": None, "added_at": "2026-12-14",
    }
    r.update(kw)
    return r


def test_save_load_roundtrip_with_assets(tmp_path):
    st = Store(tmp_path)
    st.save(record(), thumb_source=make_png(), original=b"%PDF-1.4", ext=".pdf")
    loaded = st.load("aaaaaaaaaaaa")
    assert loaded["thumbnail"] == "thumbs/aaaaaaaaaaaa.webp"
    assert loaded["original"] == "originals/aaaaaaaaaaaa.pdf"
    assert (tmp_path / "data/thumbs/aaaaaaaaaaaa.webp").stat().st_size > 0
    assert (tmp_path / "data/originals/aaaaaaaaaaaa.pdf").read_bytes() == b"%PDF-1.4"
    assert json.loads((tmp_path / "data/certificates/aaaaaaaaaaaa.json").read_text("utf-8"))["id"] == "aaaaaaaaaaaa"


def test_save_without_assets_leaves_paths_null(tmp_path):
    st = Store(tmp_path)
    st.save(record(), thumb_source=None, original=None, ext=None)
    assert st.load("aaaaaaaaaaaa")["thumbnail"] is None


def test_has_detects_duplicates_by_id(tmp_path):
    st = Store(tmp_path)
    assert not st.has("aaaaaaaaaaaa")
    st.save(record(), None, None, None)
    assert st.has("aaaaaaaaaaaa")


def test_invalid_ids_are_rejected_everywhere(tmp_path):
    st = Store(tmp_path)
    for bad in ("../../etc/passwd", "AAAA", "", "aaaaaaaaaaaaa"):
        with pytest.raises(ValueError):
            st.load(bad)
        with pytest.raises(ValueError):
            st.set_status(bad, "ok")
        with pytest.raises(ValueError):
            st.has(bad)


def test_approve_flips_status_only(tmp_path):
    st = Store(tmp_path)
    st.save(record(status="needs-review", issues=["x"]), None, None, None)
    st.set_status("aaaaaaaaaaaa", "ok")
    r = st.load("aaaaaaaaaaaa")
    assert r["status"] == "ok" and r["issues"] == ["x"]


def test_corrupt_thumbnail_source_does_not_block_save(tmp_path):
    st = Store(tmp_path)
    st.save(record(), thumb_source=b"not an image", original=None, ext=None)
    assert st.load("aaaaaaaaaaaa")["thumbnail"] is None


def test_build_index_publishes_only_ok_and_strips_private_fields(tmp_path):
    st = Store(tmp_path)
    st.save(record("aaaaaaaaaaaa"), make_png(), b"%PDF", ".pdf")
    st.save(record("bbbbbbbbbbbb", status="needs-review"), make_png(), None, None)
    out = tmp_path / "public"
    index = st.build_index(out, publish_originals=False, site_meta={"title": "X"}, demo=False)
    ids = [i["id"] for i in index["items"]]
    assert ids == ["aaaaaaaaaaaa"]
    item = index["items"][0]
    assert not (PUBLIC_KEYS_FORBIDDEN & item.keys())
    assert item["thumbnail"] == "assets/thumbs/aaaaaaaaaaaa.webp"
    assert item["original"] is None
    assert (out / "assets/thumbs/aaaaaaaaaaaa.webp").exists()
    assert not (out / "assets/thumbs/bbbbbbbbbbbb.webp").exists()
    on_disk = json.loads((out / "data/certificates.json").read_text("utf-8"))
    assert on_disk["meta"]["count"] == 1 and on_disk["meta"]["demo"] is False and on_disk["meta"]["site"] == {"title": "X"}


def test_build_index_can_publish_originals_and_sorts_newest_first(tmp_path):
    st = Store(tmp_path)
    st.save(record("aaaaaaaaaaaa", issue_date="2024-01-01"), None, b"%PDF", ".pdf")
    st.save(record("bbbbbbbbbbbb", issue_date="2025-06"), None, b"%PDF", ".pdf")
    st.save(record("cccccccccccc", issue_date=None), None, None, None)
    out = tmp_path / "public"
    index = st.build_index(out, publish_originals=True, site_meta={}, demo=True)
    assert [i["id"] for i in index["items"]] == ["bbbbbbbbbbbb", "aaaaaaaaaaaa", "cccccccccccc"]
    assert index["items"][0]["original"] == "assets/files/bbbbbbbbbbbb.pdf"
    assert (out / "assets/files/bbbbbbbbbbbb.pdf").exists()
    assert index["meta"]["demo"] is True


def test_build_index_with_no_data_is_valid(tmp_path):
    index = Store(tmp_path).build_index(tmp_path / "public", False, {}, False)
    assert index["items"] == [] and index["meta"]["count"] == 0


def test_build_index_exposes_kind_and_parents_with_defaults(tmp_path):
    st = Store(tmp_path)
    st.save(record("aaaaaaaaaaaa", kind="specialization", parents=[]), None, None, None)
    st.save(record("bbbbbbbbbbbb", kind="course", parents=["aaaaaaaaaaaa"]), None, None, None)
    st.save(record("cccccccccccc"), None, None, None)  # legacy record without the new fields
    idx = Store(tmp_path).build_index(tmp_path / "public", False, {}, False)
    by = {i["id"]: i for i in idx["items"]}
    assert (by["aaaaaaaaaaaa"]["kind"], by["aaaaaaaaaaaa"]["parents"]) == ("specialization", [])
    assert (by["bbbbbbbbbbbb"]["kind"], by["bbbbbbbbbbbb"]["parents"]) == ("course", ["aaaaaaaaaaaa"])
    assert (by["cccccccccccc"]["kind"], by["cccccccccccc"]["parents"]) == ("certificate", [])


def test_build_index_applies_curation_and_drops_parents_that_are_not_published(tmp_path):
    st = Store(tmp_path)
    st.save(record("aaaaaaaaaaaa", title="AI For Business", issuer=None, status="needs-review"), None, None, None)
    st.save(record("bbbbbbbbbbbb", title="AI Strategy"), None, None, None)
    st.save(record("cccccccccccc", title="Hijo huérfano", kind="course", parents=["dddddddddddd"]), None, None, None)
    cur = {"programs": [{"id": "aaaaaaaaaaaa", "kind": "specialization", "issuer": "Wharton Online",
                         "publish": True, "courses": ["AI Strategy"]}]}
    idx = st.build_index(tmp_path / "public", False, {}, False, curation=cur)
    by = {i["id"]: i for i in idx["items"]}
    assert by["aaaaaaaaaaaa"]["kind"] == "specialization" and by["aaaaaaaaaaaa"]["issuer"] == "Wharton Online"
    assert by["bbbbbbbbbbbb"]["parents"] == ["aaaaaaaaaaaa"]
    assert by["cccccccccccc"]["parents"] == []          # el padre no existe: nunca ocultar un curso por eso
    idx2 = st.build_index(tmp_path / "public2", False, {}, False)
    assert [i["id"] for i in idx2["items"]] == ["bbbbbbbbbbbb", "cccccccccccc"] or len(idx2["items"]) == 2


def test_build_index_unifies_skills_and_publishes_tools(tmp_path):
    st = Store(tmp_path)
    st.save(record("aaaaaaaaaaaa", title="A", skills=["AI", "Ciberseguridad", "python"], tools=["Excel"]), None, None, None)
    st.save(record("bbbbbbbbbbbb", title="B", skills=["Artificial Intelligence", "Python", "Python"]), None, None, None)
    (tmp_path / "data" / "skill_aliases.json").write_text('{"excel": "Microsoft Excel"}', "utf-8")
    idx = st.build_index(tmp_path / "public", False, {}, False)
    by = {i["id"]: i for i in idx["items"]}
    assert by["aaaaaaaaaaaa"]["skills"] == ["Artificial Intelligence", "Cybersecurity", "Python"]
    assert by["bbbbbbbbbbbb"]["skills"] == ["Artificial Intelligence", "Python"]
    assert by["aaaaaaaaaaaa"]["tools"] == ["Microsoft Excel"] and by["bbbbbbbbbbbb"]["tools"] == []


def test_coursera_and_edx_records_never_publish_model_guessed_skills(tmp_path):
    st = Store(tmp_path)
    st.save(record("aaaaaaaaaaaa", title="C1", skills=["Inventada"], tools=["X"], verification_url="https://coursera.org/verify/ABC123"), None, None, None)
    st.save(record("bbbbbbbbbbbb", title="C2", skills=["Oficial"], skills_source="web", verification_url="https://coursera.org/verify/DEF456"), None, None, None)
    st.save(record("cccccccccccc", title="E1", skills=["Inventada edX"], verification_url="https://credentials.edx.org/credentials/abc/"), None, None, None)
    st.save(record("dddddddddddd", title="H1", skills=["SQL"], verification_url="https://www.hackerrank.com/certificates/x"), None, None, None)
    by = {i["id"]: i for i in st.build_index(tmp_path / "public", False, {}, False)["items"]}
    assert by["aaaaaaaaaaaa"]["skills"] == [] and by["aaaaaaaaaaaa"]["tools"] == []
    assert by["bbbbbbbbbbbb"]["skills"] == ["Oficial"]
    assert by["cccccccccccc"]["skills"] == []
    assert by["dddddddddddd"]["skills"] == ["SQL"]
    assert st.load("aaaaaaaaaaaa")["skills"] == ["Inventada"]  # el registro guardado no se toca
