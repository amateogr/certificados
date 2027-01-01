import datetime as dt

from certfolio.schema import CATEGORIES, KINDS, normalize_record

SRC = {"type": "file", "name": "c.pdf", "url": None, "sha256": "ab" * 32}
TODAY = dt.date(2026, 12, 14)
GOOD_CONF = {"title": 0.95, "issuer": 0.95, "issue_date": 0.9}


def raw(**kw):
    base = {
        "title": "Machine Learning Specialization",
        "issuer": "DeepLearning.AI",
        "issue_date": "2025-03-02",
        "expiry_date": None,
        "category": CATEGORIES[0],
        "skills": ["Python", "Regression"],
        "credential_id": "ABC123",
        "verification_url": None,
        "language": "en",
        "summary": "Curso de ML.",
        "confidence": dict(GOOD_CONF),
    }
    base.update(kw)
    return base


def norm(r, **kw):
    return normalize_record(r, SRC, today=TODAY, **kw)


def test_valid_record_is_ok_and_id_comes_from_hash():
    rec, issues = norm(raw())
    assert rec["status"] == "ok"
    assert rec["id"] == "ab" * 6
    assert rec["added_at"] == "2026-12-14"
    assert issues == []


def test_unknown_keys_from_the_model_are_dropped():
    rec, _ = norm(raw(status="ok", id="../../x", is_admin=True, thumbnail="//evil"))
    assert "is_admin" not in rec
    assert rec["id"] == "ab" * 6
    assert rec["thumbnail"] is None


def test_partial_dates_are_accepted():
    assert norm(raw(issue_date="2025"))[0]["issue_date"] == "2025"
    assert norm(raw(issue_date="2025-03"))[0]["issue_date"] == "2025-03"


def test_invalid_and_future_dates_become_none_with_issue():
    for bad in ("2025-13-01", "March 2025", "2025-02-30", "1980-01-01", "2030-01-01"):
        rec, issues = norm(raw(issue_date=bad))
        assert rec["issue_date"] is None, bad
        assert any("issue_date" in i for i in issues), bad


def test_expiry_before_issue_is_dropped():
    rec, issues = norm(raw(issue_date="2025-03-02", expiry_date="2024-01-01"))
    assert rec["expiry_date"] is None
    assert any("expiry_date" in i for i in issues)


def test_unknown_category_falls_back_to_otro():
    rec, issues = norm(raw(category="Wizardry"))
    assert rec["category"] == "Otro"
    assert any("category" in i for i in issues)


def test_category_match_is_case_insensitive():
    rec, _ = norm(raw(category=CATEGORIES[1].upper()))
    assert rec["category"] == CATEGORIES[1]


def test_unsafe_verification_urls_are_dropped():
    for bad in ("http://x.org/v", "javascript:alert(1)", "https://user:pw@x.org/", "https://127.0.0.1/x", "data:text/html,hi"):
        rec, _ = norm(raw(verification_url=bad))
        assert rec["verification_url"] is None, bad


def test_https_verification_url_kept_without_fragment():
    rec, _ = norm(raw(verification_url="https://www.credly.com/badges/abc#frag"))
    assert rec["verification_url"] == "https://www.credly.com/badges/abc"


def test_skills_are_cleaned_deduped_and_capped():
    skills = ["Python", "python", "  SQL ", "<i>C++</i>", ""] + [f"s{i}" for i in range(40)]
    rec, _ = norm(raw(skills=skills))
    assert rec["skills"][:3] == ["Python", "SQL", "C++"]
    assert len(rec["skills"]) == 15


def test_text_fields_are_sanitized():
    rec, _ = norm(raw(title="<script>alert(1)</script>Titulo\x00", issuer="  Uni‮versidad "))
    assert rec["title"] == "alert(1)Titulo"
    assert rec["issuer"] == "Universidad"


def test_missing_title_or_issuer_needs_review():
    assert norm(raw(title=None))[0]["status"] == "needs-review"
    assert norm(raw(issuer=""))[0]["status"] == "needs-review"


def test_low_confidence_needs_review():
    rec, issues = norm(raw(confidence={"title": 0.95, "issuer": 0.4, "issue_date": 0.9}))
    assert rec["status"] == "needs-review"
    assert any("issuer" in i for i in issues)


def test_missing_confidence_is_treated_as_low():
    assert norm(raw(confidence=None))[0]["status"] == "needs-review"


def test_confidence_is_clamped_and_filtered():
    rec, _ = norm(raw(confidence={"title": 7, "issuer": -1, "issue_date": "x", "bogus": 1}))
    assert rec["confidence"] == {"title": 1.0, "issuer": 0.0, "issue_date": 0.0}


def test_injection_flag_forces_review():
    rec, issues = norm(raw(), injection=True)
    assert rec["status"] == "needs-review"
    assert any("injection" in i for i in issues)


def test_grounding_title_and_issuer_must_appear_in_source_text():
    text = "Certificate of Completion Machine Learning Specialization DeepLearning.AI 2025"
    assert norm(raw(), source_text=text)[0]["status"] == "ok"
    bad, issues = norm(raw(title="Quantum Cooking Masterclass"), source_text=text)
    assert bad["status"] == "needs-review"
    assert any("not found in source" in i for i in issues)


def test_grounding_is_accent_and_case_insensitive():
    text = "UNIVERSIDAD NACIONAL AUTONOMA DE MEXICO diploma de analisis de datos"
    rec, _ = norm(
        raw(title="Diploma de Análisis de Datos", issuer="Universidad Nacional Autónoma de México"),
        source_text=text,
    )
    assert rec["status"] == "ok"


def test_verification_url_must_appear_in_source_text():
    text = "Verify at https://www.credly.com/badges/abc\n Machine Learning Specialization DeepLearning.AI"
    ok, _ = norm(raw(verification_url="https://www.credly.com/badges/abc"), source_text=text)
    assert ok["verification_url"] == "https://www.credly.com/badges/abc"
    fake, issues = norm(raw(verification_url="https://evil.example/badge"), source_text=text)
    assert fake["verification_url"] is None
    assert any("verification_url" in i for i in issues)


def test_url_source_defaults_verification_url_to_source_url():
    src = {"type": "url", "name": None, "url": "https://www.credly.com/badges/xyz", "sha256": "cd" * 32}
    rec, _ = normalize_record(raw(), src, today=TODAY)
    assert rec["verification_url"] == "https://www.credly.com/badges/xyz"


def test_source_metadata_is_sanitized_and_does_not_trust_model():
    src = {"type": "file", "name": "<b>x</b>.pdf", "url": None, "sha256": "ab" * 32}
    rec, _ = normalize_record(raw(), src, today=TODAY)
    assert rec["source"] == {"type": "file", "name": "x.pdf", "url": None, "sha256": "ab" * 32}


# ---- kind / parents / categories ----

def test_new_categories_exist_before_otro():
    assert "Finanzas y economía" in CATEGORIES and "Humanidades y derecho" in CATEGORIES
    assert CATEGORIES[-1] == "Otro"


def test_kind_defaults_to_certificate_and_model_cannot_set_it():
    rec, _ = norm(raw(kind="specialization", parents=["aaaaaaaaaaaa"]))
    assert rec["kind"] == "certificate" and rec["parents"] == []


def test_kind_and_parents_are_accepted_from_trusted_caller():
    rec, _ = normalize_record(raw(), SRC, today=TODAY, kind="course", parents=["a" * 12, "b" * 12, "a" * 12])
    assert rec["kind"] == "course" and rec["parents"] == ["a" * 12, "b" * 12]


def test_unknown_kind_and_invalid_parent_ids_are_discarded():
    rec, _ = normalize_record(raw(), SRC, today=TODAY, kind="wizard", parents=["../x", "ZZ", "c" * 12, 5])
    assert rec["kind"] == "certificate" and rec["parents"] == ["c" * 12]


def test_all_kinds_are_known():
    assert set(KINDS) == {"certificate", "course", "specialization", "professional-certificate", "badge", "recognition"}


def test_coursera_single_date_read_as_expiry_becomes_issue_date():
    rec, _ = norm(raw(issue_date=None, expiry_date="2026-12-01",
                      verification_url="https://coursera.org/verify/8LTFH1O6UVPL",
                      confidence={"title": 0.95, "issuer": 0.95, "issue_date": 0.0, "expiry_date": 1.0}))
    assert (rec["issue_date"], rec["expiry_date"], rec["status"]) == ("2026-12-01", None, "ok")


def test_non_coursera_expiry_without_issue_date_is_kept():
    rec, _ = norm(raw(issue_date=None, expiry_date="2026-12-01", verification_url="https://example.org/c/1"))
    assert (rec["issue_date"], rec["expiry_date"]) == (None, "2026-12-01")


def test_coursera_credential_id_loses_pdf_letter_spacing():
    rec, _ = norm(raw(credential_id="HWMIHR0VZRA J", verification_url="https://coursera.org/verify/HWMIHR0VZRAJ"))
    assert rec["credential_id"] == "HWMIHR0VZRAJ"


def test_credential_id_with_meaningful_spaces_is_untouched():
    rec, _ = norm(raw(credential_id="SS-01 Foja 082", verification_url="https://coursera.org/verify/HWMIHR0VZRAJ"))
    assert rec["credential_id"] == "SS-01 Foja 082"
