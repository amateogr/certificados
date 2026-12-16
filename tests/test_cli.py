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
