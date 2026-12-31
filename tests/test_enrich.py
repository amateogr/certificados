import pytest

from certfolio.enrich import find_course_link, run_enrich
from certfolio.netguard import FetchError
from certfolio.store import Store

PAGE = "<h2>Skills you will gain</h2><ul><li>Generative AI</li><li>Data Ethics</li></ul><h2>Tools you'll learn</h2><span>Blockchain</span>"
URL = "https://coursera.org/verify/specialization/FJXUNADCA0O9"


def rec(i="aaaaaaaaaaaa", **kw):
    r = {
        "id": i, "title": "AI For Business", "issuer": "Wharton Online", "issue_date": "2026-12-28", "expiry_date": None,
        "category": "Otro", "skills": ["Rule-based systems", "AI"], "credential_id": "FJXUNADCA0O9", "verification_url": URL,
        "language": "en", "summary": None, "confidence": {}, "status": "ok", "issues": [],
        "source": {"type": "file", "name": "a.pdf", "url": None, "sha256": i * 5 + "abcd"},
        "thumbnail": None, "original": None, "added_at": "2026-12-28",
    }
    r.update(kw)
    return r


def store(tmp_path, *records):
    st = Store(tmp_path)
    for r in records:
        st.save(r, None, None, None)
    return st


def fetcher(pages):
    calls = []

    def fetch(url):
        calls.append(url)
        page = pages.get(url)
        if isinstance(page, Exception):
            raise page
        if page is None:
            raise FetchError("HTTP 404")
        return page
    fetch.calls = calls
    return fetch


def test_web_skills_replace_image_skills_and_keep_the_old_ones_for_audit(tmp_path):
    st = store(tmp_path, rec())
    res = run_enrich(st, fetcher({URL: PAGE}), {}, apply=True)
    r = st.load("aaaaaaaaaaaa")
    assert r["skills"] == ["Generative AI", "Data Ethics"] and r["tools"] == ["Blockchain"]
    assert r["skills_source"] == "web" and r["skills_image"] == ["Rule-based systems", "AI"]
    assert res[0]["status"] == "updated"


def test_dry_run_changes_nothing(tmp_path):
    st = store(tmp_path, rec())
    res = run_enrich(st, fetcher({URL: PAGE}), {}, apply=False)
    assert res[0]["status"] == "updated" and st.load("aaaaaaaaaaaa")["skills"] == ["Rule-based systems", "AI"]


def test_second_run_is_idempotent(tmp_path):
    st = store(tmp_path, rec())
    run_enrich(st, fetcher({URL: PAGE}), {}, apply=True)
    assert run_enrich(st, fetcher({URL: PAGE}), {}, apply=True)[0]["status"] == "unchanged"
    assert st.load("aaaaaaaaaaaa")["skills_image"] == ["Rule-based systems", "AI"]


def test_pasted_text_wins_over_web_and_matches_by_credential_id_or_title(tmp_path):
    st = store(tmp_path, rec(), rec("bbbbbbbbbbbb", title="Otro", credential_id=None, verification_url="https://coursera.org/verify/ZZZ"))
    pasted = {"fjxunadca0o9": {"skills": ["SQL"], "tools": []}, "otro": {"skills": ["Excel"], "tools": ["Tableau"]}}
    f = fetcher({})
    run_enrich(st, f, pasted, apply=True)
    assert f.calls == []
    assert st.load("aaaaaaaaaaaa")["skills"] == ["SQL"] and st.load("aaaaaaaaaaaa")["skills_source"] == "manual"
    assert st.load("bbbbbbbbbbbb")["tools"] == ["Tableau"]


def test_manual_skills_are_never_overwritten_by_web(tmp_path):
    st = store(tmp_path, rec(skills=["SQL"], skills_source="manual", skills_image=["x"]))
    res = run_enrich(st, fetcher({URL: PAGE}), {}, apply=True)
    assert res[0]["status"] == "skipped" and st.load("aaaaaaaaaaaa")["skills"] == ["SQL"]


def test_fetch_error_keeps_record_and_continues_with_the_rest(tmp_path):
    u2 = "https://coursera.org/verify/OK123456"
    st = store(tmp_path, rec(), rec("bbbbbbbbbbbb", credential_id="OK123456", verification_url=u2, title="Dos"))
    res = run_enrich(st, fetcher({URL: FetchError("HTTP 403"), u2: PAGE}), {}, apply=True)
    by = {r["id"]: r for r in res}
    assert by["aaaaaaaaaaaa"]["status"] == "error" and "403" in by["aaaaaaaaaaaa"]["message"]
    assert st.load("aaaaaaaaaaaa")["skills"] == ["Rule-based systems", "AI"]
    assert st.load("bbbbbbbbbbbb")["skills_source"] == "web"


def test_page_without_sections_reports_no_official_and_changes_nothing(tmp_path):
    st = store(tmp_path, rec())
    res = run_enrich(st, fetcher({URL: "<html><div id='root'></div></html>"}), {}, apply=True)
    assert res[0]["status"] == "no-official" and st.load("aaaaaaaaaaaa")["skills"] == ["Rule-based systems", "AI"]


def test_follows_course_link_when_verify_page_has_no_sections(tmp_path):
    course = "https://www.coursera.org/specializations/ai-for-business"
    st = store(tmp_path, rec())
    page = f'<a href="{course}">AI For Business</a>'
    run_enrich(st, fetcher({URL: page, course: PAGE}), {}, apply=True)
    assert st.load("aaaaaaaaaaaa")["skills"] == ["Generative AI", "Data Ethics"]


def test_find_course_link_only_accepts_coursera_https_course_urls():
    ok = '<a href="/learn/python-basics">x</a>'
    assert find_course_link(ok, "https://www.coursera.org/verify/A") == "https://www.coursera.org/learn/python-basics"
    bad = '<a href="https://evil.com/learn/x">x</a><a href="http://www.coursera.org/learn/y">y</a><a href="javascript:alert(1)">z</a>'
    assert find_course_link(bad, "https://www.coursera.org/verify/A") is None


def test_only_coursera_and_edx_records_are_touched_and_only_filter_works(tmp_path):
    st = store(tmp_path, rec(), rec("bbbbbbbbbbbb", verification_url="https://www.hackerrank.com/certificates/x", title="H"),
               rec("cccccccccccc", verification_url=None, title="N"))
    f = fetcher({URL: PAGE})
    res = run_enrich(st, f, {}, apply=True)
    assert [r["id"] for r in res] == ["aaaaaaaaaaaa"] and f.calls == [URL]
    assert run_enrich(st, f, {}, apply=True, only="bbbbbbbbbbbb") == []


def test_debug_dir_saves_fetched_html(tmp_path):
    st = store(tmp_path, rec())
    run_enrich(st, fetcher({URL: PAGE}), {}, apply=False, debug_dir=tmp_path / "dbg")
    assert (tmp_path / "dbg" / "aaaaaaaaaaaa.html").read_text("utf-8") == PAGE


def test_course_link_must_match_the_record_title_not_just_be_the_first_link():
    html = ('<a href="/learn/google-ai-essentials">x</a><a href="/specializations/ai-for-business">y</a>')
    base = "https://www.coursera.org/verify/A"
    assert find_course_link(html, base, "AI For Business") == "https://www.coursera.org/specializations/ai-for-business"
    assert find_course_link('<a href="/learn/google-ai-essentials">x</a>', base, "AI For Business") is None


def test_followed_page_about_another_course_is_rejected(tmp_path):
    course = "https://www.coursera.org/specializations/ai-for-business"
    other = "<title>Google AI Essentials | Coursera</title>" + PAGE
    st = store(tmp_path, rec())
    res = run_enrich(st, fetcher({URL: f'<a href="{course}">AI For Business</a>', course: other}), {}, apply=True)
    assert res[0]["status"] == "no-official" and st.load("aaaaaaaaaaaa")["skills"] == ["Rule-based systems", "AI"]


def test_followed_page_with_matching_title_is_accepted(tmp_path):
    course = "https://www.coursera.org/specializations/ai-for-business"
    good = "<title>AI For Business | Coursera</title>" + PAGE
    st = store(tmp_path, rec())
    run_enrich(st, fetcher({URL: f'<a href="{course}">x</a>', course: good}), {}, apply=True)
    assert st.load("aaaaaaaaaaaa")["skills"] == ["Generative AI", "Data Ethics"]


def test_bad_web_data_from_a_previous_run_reverts_to_image_skills(tmp_path):
    st = store(tmp_path, rec(skills=["Basura", "Vibe coding"], tools=["X"], skills_source="web", skills_image=["Rule-based systems", "AI"]))
    res = run_enrich(st, fetcher({URL: "<div id='root'></div>"}), {}, apply=True)
    r = st.load("aaaaaaaaaaaa")
    assert res[0]["status"] == "reverted"
    assert r["skills"] == ["Rule-based systems", "AI"] and r["tools"] == [] and "skills_source" not in r


def test_network_error_does_not_revert_previous_web_data(tmp_path):
    st = store(tmp_path, rec(skills=["Generative AI"], skills_source="web", skills_image=["x"]))
    res = run_enrich(st, fetcher({URL: FetchError("HTTP 429")}), {}, apply=True)
    assert res[0]["status"] == "error" and st.load("aaaaaaaaaaaa")["skills"] == ["Generative AI"]


def test_pending_only_skips_records_that_already_have_official_skills(tmp_path):
    u2 = "https://coursera.org/verify/OK123456"
    st = store(tmp_path, rec(skills=["Generative AI"], skills_source="web", skills_image=["x"]),
               rec("bbbbbbbbbbbb", credential_id="OK123456", verification_url=u2, title="Dos"))
    f = fetcher({URL: PAGE, u2: PAGE})
    res = run_enrich(st, f, {}, apply=True, pending=True)
    assert [r["id"] for r in res] == ["bbbbbbbbbbbb"] and f.calls == [u2]


def test_truncated_verification_url_is_rebuilt_from_the_credential_id(tmp_path):
    good = "https://coursera.org/verify/specialization/FJXUNADCA0O9"
    st = store(tmp_path, rec(verification_url="https://coursera.org/verify/specializat", kind="specialization"))
    f = fetcher({good: PAGE})
    res = run_enrich(st, f, {}, apply=True)
    assert res[0]["status"] == "updated" and good in f.calls
    assert st.load("aaaaaaaaaaaa")["skills_source"] == "web"


def test_course_url_is_rebuilt_without_the_specialization_segment(tmp_path):
    good = "https://coursera.org/verify/FJXUNADCA0O9"
    st = store(tmp_path, rec(verification_url="https://coursera.org/verif", kind="course"))
    run_enrich(st, fetcher({good: PAGE}), {}, apply=True)
    assert st.load("aaaaaaaaaaaa")["skills_source"] == "web"


def test_no_official_writes_a_compact_diagnosis_file(tmp_path):
    html = "<html><title>Algo | Coursera</title><body><h2>Overview</h2><p>Skills</p><script>{\"skillTags\":[\"A\"]}</script></body></html>"
    st = store(tmp_path, rec())
    run_enrich(st, fetcher({URL: html}), {}, apply=False, debug_dir=tmp_path / "dbg")
    diag = (tmp_path / "dbg" / "diagnostico.txt").read_text("utf-8")
    assert "aaaaaaaaaaaa" in diag and "Algo" in diag and "skillTags" in diag and "Overview" in diag


EMPTY = "<html><title>X | Coursera</title><body><h2>Overview</h2></body></html>"


def _program_and_children(tmp_path, child_pages):
    p_url = "https://coursera.org/verify/specialization/PROG12345678"
    recs = [rec("aaaaaaaaaaaa", kind="specialization", title="Programa", credential_id="PROG12345678", verification_url=p_url)]
    pages = {p_url: EMPTY}
    for n, (cid, html) in enumerate(child_pages.items()):
        u = f"https://coursera.org/verify/{cid}"
        recs.append(rec(f"{n + 1:012d}", kind="course", title=f"Curso {n}", credential_id=cid, verification_url=u, parents=["aaaaaaaaaaaa"]))
        pages[u] = html
    return store(tmp_path, *recs), fetcher(pages)


def _page(*skills):
    return "<h2>Skills you will gain</h2><ul>" + "".join(f"<li>{s}</li>" for s in skills) + "</ul>"


def test_specialization_without_own_list_gets_union_of_its_courses_official_skills(tmp_path):
    st, f = _program_and_children(tmp_path, {"CHILD0000001": _page("SQL", "Python"), "CHILD0000002": _page("Python", "Statistics")})
    res = {r["id"]: r for r in run_enrich(st, f, {}, apply=True)}
    r = st.load("aaaaaaaaaaaa")
    assert res["aaaaaaaaaaaa"]["status"] == "derived"
    assert r["skills"] == ["Python", "SQL", "Statistics"] and r["skills_source"] == "web-courses"
    assert r["skills_image"] == ["Rule-based systems", "AI"]


def test_specialization_stays_without_skills_if_no_course_has_official_ones(tmp_path):
    st, f = _program_and_children(tmp_path, {"CHILD0000001": EMPTY})
    res = {r["id"]: r for r in run_enrich(st, f, {}, apply=True)}
    assert res["aaaaaaaaaaaa"]["status"] == "no-official" and "skills_source" not in st.load("aaaaaaaaaaaa")


def test_derived_skills_are_replaced_when_the_page_later_has_its_own_list(tmp_path):
    st, f = _program_and_children(tmp_path, {"CHILD0000001": _page("SQL")})
    run_enrich(st, f, {}, apply=True)
    p_url = "https://coursera.org/verify/specialization/PROG12345678"
    run_enrich(st, fetcher({p_url: _page("Propia"), "https://coursera.org/verify/CHILD0000001": _page("SQL")}), {}, apply=True)
    assert st.load("aaaaaaaaaaaa")["skills"] == ["Propia"] and st.load("aaaaaaaaaaaa")["skills_source"] == "web"


def test_dry_run_reports_derived_without_writing(tmp_path):
    st, f = _program_and_children(tmp_path, {"CHILD0000001": _page("SQL")})
    res = {r["id"]: r for r in run_enrich(st, f, {}, apply=False)}
    assert res["aaaaaaaaaaaa"]["status"] == "derived" and "skills_source" not in st.load("aaaaaaaaaaaa")


HOME_SHELL = "<html><title>Coursera | Online Courses &amp; Credentials From Top Educators. Join for Free | Coursera</title><body><h2>Skills</h2></body></html>"


def test_alternate_urls_are_not_tried_when_the_recorded_page_loaded(tmp_path):
    st = store(tmp_path, rec(kind="specialization"))
    f = fetcher({URL: EMPTY})
    res = run_enrich(st, f, {}, apply=False, debug_dir=tmp_path / "dbg")
    assert res[0]["status"] == "no-official" and f.calls == [URL]
    assert (tmp_path / "dbg" / "aaaaaaaaaaaa.html").read_text("utf-8") == EMPTY
    assert URL in (tmp_path / "dbg" / "diagnostico.txt").read_text("utf-8")


def test_alternates_are_tried_when_the_recorded_page_is_the_generic_homepage(tmp_path):
    good = "https://coursera.org/verify/professional-cert/FJXUNADCA0O9"
    st = store(tmp_path, rec(kind="professional-certificate"))
    run_enrich(st, fetcher({URL: HOME_SHELL, good: PAGE}), {}, apply=True)
    assert st.load("aaaaaaaaaaaa")["skills_source"] == "web"


def test_progress_callback_receives_each_record_as_it_is_processed(tmp_path):
    seen = []
    st = store(tmp_path, rec(), rec("bbbbbbbbbbbb", verification_url="https://coursera.org/verify/OK123456", credential_id="OK123456", title="Dos"))
    run_enrich(st, fetcher({URL: PAGE, "https://coursera.org/verify/OK123456": PAGE}), {}, apply=False, progress=seen.append)
    assert [r["id"] for r in seen] == ["aaaaaaaaaaaa", "bbbbbbbbbbbb"]


def test_real_verify_page_has_the_homepage_title_and_is_still_read(tmp_path):
    # Coursera pone el <title> de su inicio también en las verify reales: no se puede descartar por el título
    real = '<html><title data-rh="true">Coursera | Online Courses &amp; Credentials From Top Educators. Join for Free | Coursera</title><body>' + PAGE + "</body></html>"
    st = store(tmp_path, rec(kind="course"))
    f = fetcher({URL: real})
    res = run_enrich(st, f, {}, apply=True)
    assert res[0]["status"] == "updated" and st.load("aaaaaaaaaaaa")["skills"] == ["Generative AI", "Data Ethics"]
    assert f.calls == [URL]


def test_real_page_fixture_with_homepage_title_gives_official_skills(tmp_path):
    html = open("tests/fixtures/coursera_verify_excerpt.html", encoding="utf-8").read()
    html = html.replace("<html>", '<html><title>Coursera | Online Courses &amp; Credentials From Top Educators. Join for Free | Coursera</title>', 1)
    st = store(tmp_path, rec(kind="course"))
    run_enrich(st, fetcher({URL: html}), {}, apply=True)
    assert st.load("aaaaaaaaaaaa")["skills_source"] == "web"
