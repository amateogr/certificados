import json

from certfolio.skillnorm import Normalizer, load_aliases, normalize_lists


def test_case_accent_and_punctuation_variants_collapse_to_most_common_form():
    lists = [["Python", "JavaScript"], ["python", "Javascript"], ["JavaScript", "Problem Solving"], ["Problem-Solving"]]
    out = normalize_lists(lists, {})
    assert out[0] == ["Python", "JavaScript"]
    assert out[1] == ["Python", "JavaScript"]
    assert out[3] == out[2][1:] == ["Problem Solving"]


def test_seed_aliases_unify_spanish_english_and_acronyms():
    n = Normalizer(load_aliases(None), [])
    assert n.one("Ciberseguridad") == "Cybersecurity"
    assert n.one("AI") == "Artificial Intelligence"
    assert n.one("IA generativa") == "Generative AI"
    assert n.one("Matemáticas") == "Mathematics"
    assert n.one("Francés") == "French" and n.one("Français") == "French"
    assert n.one("Inglés") == "English"


def test_normalize_dedupes_within_a_record_and_keeps_order():
    out = normalize_lists([["AI", "Artificial Intelligence", "SQL", "sql"]], load_aliases(None))
    assert out == [["Artificial Intelligence", "SQL"]]


def test_user_aliases_file_overrides_seed_and_bad_file_is_ignored(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"IA": "Artificial Intelligence", "ai": "Machine Learning"}), "utf-8")
    al = load_aliases(p)
    assert Normalizer(al, []).one("AI") == "Machine Learning"
    p.write_text("{not json", "utf-8")
    assert Normalizer(load_aliases(p), []).one("AI") == "Artificial Intelligence"


def test_alias_values_are_sanitised_and_non_strings_dropped(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"x": "<b>Evil</b>", "y": 3, "z": ""}), "utf-8")
    al = load_aliases(p)
    assert al["x"] == "Evil" and "y" not in al and "z" not in al
