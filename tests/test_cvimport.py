import pytest

from certfolio.cvimport import parse_cv_markdown, parse_es_date, parse_recognitions

MD = """# Nombre

## Olimpiadas y Reconocimientos

- **Preselección estatal, Olimpiada Mexicana de Matemáticas (Colima)** (2023, 2024)
- **Taller “Ciencia Viva” en línea (6 h)** (2023)

## Habilidades Técnicas

**Lenguajes:** C

## Certificaciones (de mayor a menor relevancia)

*nota*

### 1. Informática, Algoritmos e Ingeniería de Software

| Credencial | Institución | Fecha | Verificación |
|---|---|---|---|
| Software Engineer | HackerRank | 1 ago 2026 | [hackerrank.com/certificates/5fe91a342ee2](https://www.hackerrank.com/certificates/5fe91a342ee2) |
| Go (Basic) | HackerRank | — | [hackerrank.com/certificates/bb1d2cd34a4f](https://www.hackerrank.com/certificates/bb1d2cd34a4f) |
| **Especialización: Algorithms** (4 cursos) | Stanford University | 31 jul 2026 | [x](https://www.coursera.org/account/accomplishments/specialization/088QGSP230SK) |
| ↳ Divide and Conquer, Sorting and Searching | Stanford University | 25 jul 2026 | [x](https://www.coursera.org/account/accomplishments/verify/27WUCWEQSYXM) |
| Algorithmic Toolbox | UC San Diego | 3 jul 2026 | [x](https://www.coursera.org/account/accomplishments/verify/AZBAPXLJJED0) |

### 4. Inteligencia Artificial y Ciberseguridad

| Credencial | Institución | Fecha | Verificación |
|---|---|---|---|
| AI Fluency: Framework & Foundations | Anthropic | — | Anexo 1 |
| Introduction to Cybersecurity (insignia verificada) | Cisco Networking Academy | — | [x](https://www.credly.com/badges/d4ebf5d0-2537-4e76-b5bb-a3d0a2590531) |
| **Certificado profesional: Google Cybersecurity** (9 cursos) | Google | 14 nov 2026 | [x](https://www.coursera.org/account/accomplishments/professional-cert/228BKTRV045D) |
| ↳ Accelerate Your Job Search with AI | Google | 7 mar 2026 | [x](https://www.coursera.org/account/accomplishments/verify/2J7FJGB2ZT3P) |
| **Certificado profesional: Google Project Management** (7 cursos) | Google | 7 mar 2026 | [x](https://www.coursera.org/account/accomplishments/professional-cert/6I8PLB6YZKB2) |
| ↳ Accelerate Your Job Search with AI | Google | 7 mar 2026 | [x](https://www.coursera.org/account/accomplishments/verify/2J7FJGB2ZT3P) |
| Cómo crear y lanzar una empresa (Parte I) | Santander X | 10 nov 2026 | Anexo 3 |
"""

SPEC = "https://www.coursera.org/account/accomplishments/specialization/088QGSP230SK"
CYBER = "https://www.coursera.org/account/accomplishments/professional-cert/228BKTRV045D"
PM = "https://www.coursera.org/account/accomplishments/professional-cert/6I8PLB6YZKB2"


@pytest.fixture(scope="module")
def items():
    return {i.title: i for i in parse_cv_markdown(MD)}


def test_parse_es_date():
    assert parse_es_date("1 ago 2026") == "2026-08-01"
    assert parse_es_date("31 jul 2026") == "2026-07-31"
    assert parse_es_date("10 dic 2026") == "2026-12-10"
    assert parse_es_date("5 sept 2026") == "2026-09-05"
    assert parse_es_date("—") is None and parse_es_date("") is None


@pytest.mark.parametrize("bad", ["32 ago 2026", "1 foo 2026", "agosto 2026", "1 ago 26"])
def test_parse_es_date_rejects_garbage(bad):
    with pytest.raises(ValueError):
        parse_es_date(bad)


def test_items_are_unique_and_counted(items):
    assert len(items) == 11  # duplicate "Accelerate..." merged into one


def test_title_is_cleaned_and_kind_detected(items):
    assert items["Algorithms"].kind == "specialization"
    assert items["Google Cybersecurity"].kind == "professional-certificate"
    assert items["Introduction to Cybersecurity"].kind == "badge"
    assert items["Software Engineer"].kind == "certificate"
    assert items["Algorithmic Toolbox"].kind == "course"
    assert items["Divide and Conquer, Sorting and Searching"].kind == "course"


def test_fields_are_parsed(items):
    se = items["Software Engineer"]
    assert (se.issuer, se.issue_date, se.url, se.annex, se.section) == (
        "HackerRank", "2026-08-01", "https://www.hackerrank.com/certificates/5fe91a342ee2", None, 1)
    assert items["Go (Basic)"].issue_date is None
    assert items["Introduction to Cybersecurity"].section == 4


def test_children_point_to_their_parent_and_duplicates_merge(items):
    assert items["Divide and Conquer, Sorting and Searching"].parent_keys == [SPEC]
    assert items["Algorithmic Toolbox"].parent_keys == []
    shared = items["Accelerate Your Job Search with AI"]
    assert shared.parent_keys == [CYBER, PM]
    assert items["Algorithms"].n_courses == 4 and items["Algorithms"].key == SPEC


def test_annex_rows_have_no_url(items):
    ai = items["AI Fluency: Framework & Foundations"]
    assert (ai.annex, ai.url, ai.key, ai.kind) == (1, None, "annex-1", "certificate")
    assert items["Cómo crear y lanzar una empresa (Parte I)"].annex == 3


def test_raw_row_text_supports_grounding(items):
    raw = items["Algorithms"].raw.lower()
    assert "stanford university" in raw and "algorithms" in raw


def test_orphan_child_row_is_an_error():
    md = "## Certificaciones\n### 1. X\n| a | b | c | d |\n|---|---|---|---|\n| ↳ Hijo | UC | 1 ago 2026 | [x](https://www.coursera.org/account/accomplishments/verify/AAAA) |\n"
    with pytest.raises(ValueError):
        parse_cv_markdown(md)


def test_non_https_urls_are_rejected():
    md = "## Certificaciones\n### 1. X\n| a | b | c | d |\n|---|---|---|---|\n| T | I | — | [x](http://evil.example/x) |\n"
    with pytest.raises(ValueError):
        parse_cv_markdown(md)


def test_recognitions_are_parsed_with_years():
    recs = parse_recognitions(MD)
    assert recs[0].text.startswith("Preselección estatal, Olimpiada Mexicana de Matemáticas (Colima)")
    assert recs[0].years == ["2023", "2024"]
    assert recs[1].years == ["2023"] and "Ciencia Viva" in recs[1].text
    assert len(recs) == 2
