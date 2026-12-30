from certfolio.dedupe import run
from certfolio.store import Store
from test_cli import _cv_record, root  # noqa: F401


def test_dedupe_merges_ocr_confused_pair_keeping_url_record_identity(root):
    _cv_record(root, credential_id="4d00dd48ad4f")
    st = Store(root)
    dup = dict(st.load("abcdef012345"))
    dup.update(id="111111111111", credential_id="4D0ODD48AD4F",
               kind="certificate", parents=[], title="Nuevo título", summary="s")
    st.save(dup, None, b"%PDF-1.4", ".pdf")
    assert run(root, apply=False) == [("abcdef012345", "111111111111", "Machine Learning Specialization")]
    assert st.has("111111111111")
    run(root, apply=True)
    assert not st.has("111111111111")
    k = st.load("abcdef012345")
    assert k["kind"] == "course" and k["parents"] == ["d" * 12] and k["title"] == "Nuevo título"
    assert k["original"] == "originals/abcdef012345.pdf" and (root / "data" / k["original"]).is_file()
    assert not (root / "data/originals/111111111111.pdf").exists()


def test_dedupe_tolerates_records_without_title_or_issuer(root):
    _cv_record(root, issuer=None, title=None, credential_id=None)
    st = Store(root)
    other = dict(st.load("abcdef012345"))
    other.update(id="222222222222")
    st.save(other, None, b"%PDF-1.4", ".pdf")
    assert run(root, apply=False) == []


def test_dedupe_keeps_official_skills_of_the_url_record(root):
    _cv_record(root, credential_id="4d00dd48ad4f", skills=["Generative AI"], skills_source="web", tools=["X"])
    st = Store(root)
    dup = dict(st.load("abcdef012345"))
    dup.update(id="111111111111", credential_id="4D0ODD48AD4F", skills=["Imagen"], skills_source=None, tools=[])
    st.save(dup, None, b"%PDF-1.4", ".pdf")
    run(root, apply=True)
    k = st.load("abcdef012345")
    assert k["skills"] == ["Generative AI"] and k["tools"] == ["X"] and k["skills_source"] == "web"
