import json

import pytest
from conftest import FakeProvider, make_pdf, make_png

from certfolio import cli
from certfolio.config import load_config
from certfolio.netguard import FetchResult, UnsafeURL


@pytest.fixture
def root(tmp_path):
    (tmp_path / "inbox").mkdir()
    (tmp_path / "site").mkdir()
    (tmp_path / "site/index.html").write_text("<html></html>", "utf-8")
    return tmp_path


def run(root, argv, provider=None, fetch=None, env=None):
    return cli.main(argv, env=env or {}, provider_factory=lambda cfg, env: provider or FakeProvider(),
                    fetch=fetch, root=root)


def report(root):
    return json.loads((root / "report.json").read_text("utf-8"))


def test_config_defaults_and_merge(tmp_path):
    cfg = load_config(tmp_path / "missing.json")
    assert cfg["min_confidence"] == 0.7 and "credly.com" in cfg["url_allowlist"]
    (tmp_path / "c.json").write_text(json.dumps({"min_confidence": 0.9, "limits": {"max_pdf_pages": 2}}))
    cfg = load_config(tmp_path / "c.json")
    assert cfg["min_confidence"] == 0.9 and cfg["limits"]["max_pdf_pages"] == 2
    assert cfg["limits"]["max_file_bytes"] > 0


def test_config_rejects_bad_confidence(tmp_path):
    (tmp_path / "c.json").write_text(json.dumps({"min_confidence": 5}))
    with pytest.raises(ValueError):
        load_config(tmp_path / "c.json")


def test_ingest_inbox_creates_record_and_clears_inbox(root):
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    (root / "inbox/.gitkeep").write_text("")
    assert run(root, ["ingest-inbox", "--report", "report.json"]) == 0
    rep = report(root)
    assert rep["results"][0]["status"] == "ok" and rep["results"][0]["title"] == "Machine Learning Specialization"
    assert not (root / "inbox/ml.pdf").exists() and (root / "inbox/.gitkeep").exists()
    assert len(list((root / "data/certificates").glob("*.json"))) == 1
    assert len(list((root / "data/originals").glob("*.pdf"))) == 1


def test_duplicate_file_is_reported_and_removed(root):
    data = make_pdf()
    (root / "inbox/a.pdf").write_bytes(data)
    run(root, ["ingest-inbox", "--report", "report.json"])
    (root / "inbox/again.pdf").write_bytes(data)
    run(root, ["ingest-inbox", "--report", "report.json"])
    assert report(root)["results"][0]["status"] == "duplicate"
    assert not (root / "inbox/again.pdf").exists()


def test_bad_file_goes_to_failed_with_error_note(root):
    (root / "inbox/evil.pdf").write_bytes(b"<html>")
    run(root, ["ingest-inbox", "--report", "report.json"])
    assert report(root)["results"][0]["status"] == "failed"
    assert (root / "inbox/failed/evil.pdf").exists() and (root / "inbox/failed/evil.pdf.error.txt").exists()
    # failed files are not retried on the next run
    run(root, ["ingest-inbox", "--report", "report.json"])
    assert report(root)["results"] == []


def test_llm_failure_goes_to_failed(root):
    from certfolio.llm import LLMError
    (root / "inbox/ml.png").write_bytes(make_png())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(error=LLMError("429")))
    assert report(root)["results"][0]["status"] == "failed"
    assert (root / "inbox/failed/ml.png").exists()


def test_missing_credentials_abort_run_and_keep_files_in_inbox(root, capsys):
    from certfolio.llm import make_provider
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    rc = cli.main(["ingest-inbox", "--report", "report.json"], env={}, root=root,
                  provider_factory=lambda cfg, env: make_provider(cfg, env))
    assert rc == 1
    assert (root / "inbox/ml.pdf").exists() and not (root / "inbox/failed").exists()
    assert "GITHUB_TOKEN" in capsys.readouterr().err


def test_empty_inbox_needs_no_credentials(root):
    from certfolio.llm import make_provider
    rc = cli.main(["ingest-inbox", "--report", "report.json"], env={}, root=root,
                  provider_factory=lambda cfg, env: make_provider(cfg, env))
    assert rc == 0 and report(root)["results"] == []


def test_needs_review_records_are_stored_but_not_published(root):
    (root / "inbox/ml.png").write_bytes(make_png())
    low = '{"title": "X", "issuer": "Y", "issue_date": null, "confidence": {"title": 0.2, "issuer": 0.9}}'
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(low))
    assert report(root)["results"][0]["status"] == "needs-review"
    run(root, ["build", "--out", "public"])
    idx = json.loads((root / "public/data/certificates.json").read_text("utf-8"))
    assert idx["items"] == []


def test_build_copies_site_and_publishes_ok_items(root):
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"])
    assert run(root, ["build", "--out", "public"]) == 0
    assert (root / "public/index.html").exists()
    idx = json.loads((root / "public/data/certificates.json").read_text("utf-8"))
    assert [i["title"] for i in idx["items"]] == ["Machine Learning Specialization"]
    assert idx["meta"]["site"]["title"]


def test_approve_command_publishes_item(root):
    (root / "inbox/ml.png").write_bytes(make_png())
    low = '{"title": "X", "issuer": "Y", "confidence": {"title": 0.2, "issuer": 0.9}}'
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(low))
    cid = report(root)["results"][0]["id"]
    assert run(root, ["approve", cid]) == 0
    run(root, ["build", "--out", "public"])
    idx = json.loads((root / "public/data/certificates.json").read_text("utf-8"))
    assert [i["id"] for i in idx["items"]] == [cid]


def ok_fetch(url, **kw):
    return FetchResult(url=url, content_type="text/html",
                       body=b"<title>Machine Learning Specialization</title><body>DeepLearning.AI</body>")


def test_ingest_issue_extracts_urls_and_writes_comment(root):
    body = "### Enlace\n\nhttps://www.credly.com/badges/abc\n\n### Notas\nhttp://insecure.example/x https://www.credly.com/badges/abc"
    rc = run(root, ["ingest-issue", "--body-env", "ISSUE_BODY", "--report", "report.json", "--comment-file", "c.md"],
             fetch=ok_fetch, env={"ISSUE_BODY": body})
    assert rc == 0
    rep = report(root)
    assert [r["status"] for r in rep["results"]] == ["ok"]
    assert "Machine Learning Specialization" in (root / "c.md").read_text("utf-8")


def test_ingest_issue_blocks_ssrf_targets(root):
    def blocked(url, **kw):
        raise UnsafeURL("host not in allowlist")

    body = "https://169.254.169.254/latest/meta-data"
    run(root, ["ingest-issue", "--body-env", "ISSUE_BODY", "--report", "report.json", "--comment-file", "c.md"],
        fetch=blocked, env={"ISSUE_BODY": body})
    assert report(root)["results"][0]["status"] == "failed"
    assert list((root / "data/certificates").glob("*.json")) == [] if (root / "data/certificates").exists() else True


def test_ingest_issue_without_urls_reports_nothing_found(root):
    run(root, ["ingest-issue", "--body-env", "ISSUE_BODY", "--report", "report.json", "--comment-file", "c.md"],
        env={"ISSUE_BODY": "no links here"})
    assert report(root)["results"] == []
    assert "No encontré" in (root / "c.md").read_text("utf-8")


def test_issue_urls_are_capped_and_deduped():
    body = " ".join(f"https://www.credly.com/b/{i}" for i in range(20)) + " https://www.credly.com/b/0"
    urls = cli.extract_urls(body)
    assert len(urls) == 5 and len(set(urls)) == 5


def test_validate_command_flags_corrupt_record(root):
    (root / "data/certificates").mkdir(parents=True)
    (root / "data/certificates/aaaaaaaaaaaa.json").write_text("{not json")
    assert run(root, ["validate"]) == 1


# ---------- adjuntar el archivo a un registro ya importado (p. ej. desde el CV) ----------

CV_ID = "abcdef012345"


def _cv_record(root, **over):
    from certfolio.store import Store
    rec = {
        "id": CV_ID, "title": "Machine Learning Specialization", "issuer": "DeepLearning.AI",
        "issue_date": "2025-03-02", "expiry_date": None, "category": "Ciencia de datos e IA", "kind": "course",
        "parents": ["d" * 12], "skills": ["Regresión"], "credential_id": "ABC123XYZ9",
        "verification_url": "https://www.coursera.org/account/accomplishments/verify/ABC123XYZ9",
        "language": "en", "summary": None, "confidence": {}, "status": "ok", "issues": [],
        "source": {"type": "url", "name": None, "url": "https://x.example/", "sha256": "0" * 64},
        "thumbnail": None, "original": None, "added_at": "2026-12-15",
    }
    rec.update(over)
    Store(root).save(rec, None, None, None)


def _reply(cred):
    return json.dumps({**json.loads(__import__("conftest").GOOD_JSON), "credential_id": cred})


def test_file_with_same_credential_id_is_attached_to_existing_record(root):
    _cv_record(root)
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply("abc123xyz9")))
    res = report(root)["results"][0]
    assert res["status"] == "merged" and res["id"] == CV_ID
    files = list((root / "data/certificates").glob("*.json"))
    assert [f.stem for f in files] == [CV_ID]
    rec = json.loads(files[0].read_text("utf-8"))
    assert rec["kind"] == "course" and rec["parents"] == ["d" * 12]
    assert rec["thumbnail"] == f"thumbs/{CV_ID}.webp" and rec["original"] == f"originals/{CV_ID}.pdf"
    assert (root / f"data/thumbs/{CV_ID}.webp").exists() and not (root / "inbox/ml.pdf").exists()


def test_reuploading_the_same_file_does_not_create_a_duplicate(root):
    _cv_record(root)
    for name in ("a.pdf", "b.pdf"):
        (root / "inbox" / name).write_bytes(make_pdf())
        run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply("ABC123XYZ9")))
    assert report(root)["results"][0]["status"] == "duplicate"
    assert len(list((root / "data/certificates").glob("*.json"))) == 1


def test_short_or_missing_credential_ids_never_merge(root):
    _cv_record(root, credential_id="12345", title="Otro curso distinto")
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply("12345")))
    assert report(root)["results"][0]["status"] == "ok"
    assert len(list((root / "data/certificates").glob("*.json"))) == 2


def test_file_data_takes_priority_over_cv_row_data_on_merge(root):
    _cv_record(root, title="ML Spec (CV)", issuer="DLAI", issue_date="2025-03-01", skills=["Regresión"])
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply("ABC123XYZ9")))
    rec = json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))
    assert (rec["title"], rec["issuer"], rec["issue_date"]) == ("Machine Learning Specialization", "DeepLearning.AI", "2025-03-02")
    assert rec["skills"] == ["Python", "Regression"] and rec["confidence"]["title"] == 0.95
    assert rec["verification_url"].endswith("ABC123XYZ9") and rec["kind"] == "course" and rec["status"] == "ok"


def test_unreliable_file_extraction_keeps_cv_data_but_attaches_file(root):
    _cv_record(root, title="ML Spec (CV)", issuer="DLAI")
    bad = json.dumps({**json.loads(_reply("ABC123XYZ9")), "title": "Otra cosa totalmente distinta"})
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(bad))
    rec = json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))
    assert rec["title"] == "ML Spec (CV)" and rec["thumbnail"] and rec["status"] == "ok"


# ---------- emparejado con registros existentes: IDs mal leídos y título+emisor ----------

def test_ocr_confused_credential_id_still_merges(root):
    _cv_record(root, credential_id="4d00dd48ad4f", issuer="HackerRank", title="Problem Solving (Intermediate)")
    (root / "inbox/ps.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply("ID4DOODD48AD4F")))
    assert report(root)["results"][0]["status"] == "merged"
    assert len(list((root / "data/certificates").glob("*.json"))) == 1


def test_same_title_and_issuer_merges_into_record_without_file(root):
    _cv_record(root, credential_id="d4ebf5d0-2537-4e76-b5bb-a3d0a2590531", issuer="DeepLearning.AI",
               title="Machine Learning Specialization")
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply(None)))
    assert report(root)["results"][0]["status"] == "merged"
    assert [f.stem for f in (root / "data/certificates").glob("*.json")] == [CV_ID]


def test_same_title_different_issuer_does_not_merge(root):
    _cv_record(root, issuer="Stanford University", title="Machine Learning Specialization", credential_id="ZZZZZZ9999")
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply(None)))
    assert report(root)["results"][0]["status"] == "ok"
    assert len(list((root / "data/certificates").glob("*.json"))) == 2


def test_build_and_validate_use_curation_file(root):
    from certfolio.store import Store
    _cv_record(root, title="Curso X", kind="certificate", parents=[], credential_id="XXXXXXXX1")
    Store(root).save({**json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8")),
                      "id": "111111111111", "title": "Programa Y", "kind": "certificate", "status": "needs-review",
                      "issuer": None, "credential_id": None}, None, None, None)
    (root / "data/curation.json").write_text(json.dumps(
        {"programs": [{"title": "Programa Y", "kind": "specialization", "issuer": "Univ", "publish": True,
                       "courses": ["Curso X", "no existe"]}]}), "utf-8")
    assert run(root, ["validate"]) == 0
    assert run(root, ["build", "--out", "public"]) == 0
    idx = json.loads((root / "public/data/certificates.json").read_text("utf-8"))
    by = {i["title"]: i for i in idx["items"]}
    assert by["Curso X"]["parents"] == ["111111111111"] and by["Programa Y"]["kind"] == "specialization"
    (root / "data/curation.json").write_text("{roto", "utf-8")
    assert run(root, ["validate"]) == 1


SKILLS_HTML = ("<h2>Skills you will gain</h2><ul><li>Generative AI</li><li>Data Ethics</li></ul>"
               "<h2>Tools you'll learn</h2><span>Blockchain</span>").encode()


def skills_fetch(url, **kw):
    return FetchResult(url=url, content_type="text/html", body=SKILLS_HTML)


def test_enrich_skills_dry_run_then_apply_uses_paste_file_and_web(root):
    _cv_record(root, verification_url="https://coursera.org/verify/ABC123XYZ9")
    assert run(root, ["enrich-skills"], fetch=skills_fetch) == 0
    assert json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))["skills"] == ["Regresión"]
    assert run(root, ["enrich-skills", "--apply", "--report", "r.json"], fetch=skills_fetch) == 0
    rec = json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))
    assert rec["skills"] == ["Generative AI", "Data Ethics"] and rec["tools"] == ["Blockchain"] and rec["skills_source"] == "web"
    assert json.loads((root / "r.json").read_text("utf-8"))["results"][0]["status"] == "updated"
    (root / "data/skills_paste.txt").write_text("## ABC123XYZ9\nSkills you will gain\nSQL\n", "utf-8")
    run(root, ["enrich-skills", "--apply"], fetch=skills_fetch)
    rec = json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))
    assert rec["skills"] == ["SQL"] and rec["skills_source"] == "manual"


def test_enrich_skills_network_failure_is_not_fatal(root):
    from certfolio.netguard import FetchError

    def boom(url, **kw):
        raise FetchError("HTTP 403")

    _cv_record(root, verification_url="https://coursera.org/verify/ABC123XYZ9")
    assert run(root, ["enrich-skills", "--apply"], fetch=boom) == 0
    assert json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))["skills"] == ["Regresión"]


PAGE_WITH_META = b"<title>Machine Learning Specialization</title><body>DeepLearning.AI</body>" + SKILLS_HTML
CVURL = "https://www.coursera.org/verify/ABC123XYZ9"


def test_new_coursera_record_gets_official_skills_on_ingest(root):
    def fetch(url, **kw):
        return FetchResult(url=url, content_type="text/html", body=PAGE_WITH_META)

    run(root, ["ingest-url", CVURL, "--report", "report.json"], fetch=fetch)
    rec = json.loads(next((root / "data/certificates").glob("*.json")).read_text("utf-8"))
    assert rec["skills"] == ["Generative AI", "Data Ethics"] and rec["skills_source"] == "web"


def test_ingest_still_succeeds_when_skill_page_is_unreachable(root):
    from certfolio.netguard import FetchError

    calls = []

    def fetch(url, **kw):
        calls.append(url)
        if len(calls) > 1:
            raise FetchError("HTTP 429")
        return FetchResult(url=url, content_type="text/html", body=PAGE_WITH_META)

    run(root, ["ingest-url", CVURL, "--report", "report.json"], fetch=fetch)
    assert report(root)["results"][0]["status"] == "ok"
    rec = json.loads(next((root / "data/certificates").glob("*.json")).read_text("utf-8"))
    assert rec["skills"] == ["Python", "Regression"]


def test_merge_never_replaces_official_skills_with_image_skills(root):
    _cv_record(root, skills=["Generative AI"], tools=["Blockchain"], skills_source="web")
    (root / "inbox/ml.pdf").write_bytes(make_pdf())
    run(root, ["ingest-inbox", "--report", "report.json"], provider=FakeProvider(_reply("abc123xyz9")))
    assert report(root)["results"][0]["status"] == "merged"
    rec = json.loads((root / f"data/certificates/{CV_ID}.json").read_text("utf-8"))
    assert rec["skills"] == ["Generative AI"] and rec["tools"] == ["Blockchain"] and rec["skills_source"] == "web"


def test_reupload_of_unpublished_record_says_why(root, capsys):
    low = '{"title": "X", "issuer": null, "issue_date": null, "confidence": {"title": 0.9}}'
    (root / "inbox/a.png").write_bytes(make_png())
    run(root, ["ingest-inbox"], provider=FakeProvider(low))
    capsys.readouterr()
    (root / "inbox/a.png").write_bytes(make_png())
    summary = root / "summary.md"
    run(root, ["ingest-inbox"], provider=FakeProvider(low), env={"GITHUB_STEP_SUMMARY": str(summary)})
    for text in (capsys.readouterr().out, summary.read_text("utf-8")):
        assert "sin publicar" in text and "issuer: missing" in text
