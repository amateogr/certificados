import json

import pytest

from certfolio.curation import apply_curation, cred_match, load_curation


def rec(i, title, issuer="Wharton", status="ok", kind="certificate", parents=(), cred=None):
    return {"id": i, "title": title, "issuer": issuer, "status": status, "kind": kind,
            "parents": list(parents), "credential_id": cred, "category": "Negocios", "skills": []}


P = "a" * 12
C1, C2, C3 = "b" * 12, "c" * 12, "d" * 12


def test_cred_match_tolerates_ocr_confusions():
    assert cred_match("ID4DOODD48AD4F", "4d00dd48ad4f")      # prefijo leído de más + O/0
    assert cred_match("E8193FA6F2EO", "e8193fa6f2e0")
    assert not cred_match("ABC123", "ABC124")
    assert not cred_match("12345", "12345")                   # demasiado corto
    assert not cred_match(None, "e8193fa6f2e0")


def test_program_links_courses_by_title_and_sets_kind_and_publishes_parent():
    recs = [rec(P, "AI For Business", issuer=None, status="needs-review"), rec(C1, "AI Strategy and Governance"),
            rec(C2, "Otra cosa")]
    cur = {"programs": [{"title": "AI For Business", "kind": "specialization", "issuer": "Wharton Online",
                         "publish": True, "courses": ["AI Strategy and Governance", "ai fundamentals"]}]}
    out, warns = apply_curation(recs, cur)
    by = {r["id"]: r for r in out}
    assert by[P]["kind"] == "specialization" and by[P]["status"] == "ok" and by[P]["issuer"] == "Wharton Online"
    assert by[C1]["parents"] == [P] and by[C2]["parents"] == []
    assert any("ai fundamentals" in w for w in warns)         # referencia sin resolver => aviso, no error
    assert recs[0]["status"] == "needs-review"                # no muta la entrada


def test_program_does_not_overwrite_existing_issuer_or_publish_without_flag():
    recs = [rec(P, "Prog", issuer="Real", status="needs-review"), rec(C1, "Curso")]
    out, _ = apply_curation(recs, {"programs": [{"id": P, "issuer": "Otro", "courses": [C1]}]})
    p = next(r for r in out if r["id"] == P)
    assert p["issuer"] == "Real" and p["status"] == "needs-review"


def test_ambiguous_title_is_skipped_with_warning():
    recs = [rec(P, "Prog"), rec(C1, "Game Theory", "Tokyo"), rec(C2, "Game Theory", "Stanford")]
    out, warns = apply_curation(recs, {"programs": [{"id": P, "courses": ["Game Theory"]}]})
    assert all(r["parents"] == [] for r in out) and any("ambigu" in w for w in warns)


def test_courses_resolve_by_id_and_credential_and_dedupe_parents():
    recs = [rec(P, "Prog"), rec(C1, "Uno", cred="ABCDEF123456", parents=[P]), rec(C2, "Dos")]
    out, _ = apply_curation(recs, {"programs": [{"id": P, "courses": ["abcdef123456", C2, C1]}]})
    by = {r["id"]: r for r in out}
    assert by[C1]["parents"] == [P] and by[C2]["parents"] == [P]


def test_approve_by_id_or_title_only_touches_listed_records():
    recs = [rec(C1, "Uno", status="needs-review"), rec(C2, "Dos", status="needs-review"),
            rec(C3, "Tres", status="needs-review")]
    out, _ = apply_curation(recs, {"approve": [C1, "dos"]})
    assert [r["status"] for r in out] == ["ok", "ok", "needs-review"]


def test_program_can_not_be_its_own_child():
    out, _ = apply_curation([rec(P, "Prog")], {"programs": [{"id": P, "courses": [P]}]})
    assert out[0]["parents"] == []


def test_load_curation_validates_shape(tmp_path):
    f = tmp_path / "curation.json"
    assert load_curation(tmp_path / "nope.json") == {"programs": [], "approve": []}
    f.write_text(json.dumps({"programs": [{"title": "X", "kind": "hack", "courses": ["a", 3, "b" * 500]},
                                          "basura"], "approve": ["x", 5], "extra": 1}), "utf-8")
    cur = load_curation(f)
    assert cur["programs"][0]["kind"] is None and cur["programs"][0]["courses"] == ["a"]
    assert len(cur["programs"]) == 1 and cur["approve"] == ["x"]
    f.write_text("{no json", "utf-8")
    with pytest.raises(ValueError):
        load_curation(f)
