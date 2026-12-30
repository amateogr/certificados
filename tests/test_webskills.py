from certfolio.webskills import parse_html, parse_pasted, parse_text, provider_of

PAGE = """AI For Business
Skills you will gain
Artificial Intelligence and Machine Learning (AI/ML)
Generative AI
Data Management
generative ai
Tools you'll learn
Blockchain
Share Certificate
Download Certificate
"""


def test_provider_of_detects_coursera_and_edx_only():
    assert provider_of("https://coursera.org/verify/ABC123DEF456") == "coursera"
    assert provider_of("https://www.coursera.org/account/accomplishments/verify/X") == "coursera"
    assert provider_of("https://credentials.edx.org/credentials/abcdef/") == "edx"
    assert provider_of("https://www.edx.org/learn/python") == "edx"
    assert provider_of("https://evil-coursera.org/verify/x") is None
    assert provider_of("https://coursera.org.evil.com/x") is None
    assert provider_of("http://coursera.org/verify/x") is None
    assert provider_of(None) is None


def test_parse_text_reads_both_sections_dedupes_and_stops_at_next_section():
    got = parse_text(PAGE)
    assert got["skills"] == ["Artificial Intelligence and Machine Learning (AI/ML)", "Generative AI", "Data Management"]
    assert got["tools"] == ["Blockchain"]


def test_parse_text_accepts_apostrophe_and_wording_variants():
    got = parse_text("Skills you'll gain\nSQL\nPython\n\nTools you will learn\nTableau\n")
    assert got == {"skills": ["SQL", "Python"], "tools": ["Tableau"]}


def test_parse_text_without_sections_returns_empty():
    assert parse_text("nothing useful here") == {"skills": [], "tools": []}


def test_parse_text_ignores_long_sentences_and_caps_items():
    long = "x" * 120
    got = parse_text("Skills you will gain\nSQL\n" + long + "\n" + "\n".join(f"S{i}" for i in range(60)))
    assert got["skills"][0] == "SQL" and len(got["skills"]) <= 25 and long not in got["skills"]


def test_parse_html_strips_markup_scripts_and_never_keeps_tags():
    html = ("<html><script>var skills='Skills you will gain\\nEVIL'</script><div><h2>Skills you will gain</h2>"
            "<ul><li><span>Data &amp; Analytics</span></li><li>&lt;b&gt;Bold&lt;/b&gt;</li></ul>"
            "<h2>Tools you'll learn</h2><span>Excel</span></div></html>")
    got = parse_html(html)
    assert got["skills"] == ["Data & Analytics", "Bold"]
    assert got["tools"] == ["Excel"]


def test_parse_pasted_blocks_by_reference():
    text = "## AI For Business\nSkills you will gain\nGenerative AI\nTools you'll learn\nBlockchain\n\n## FJXUNADCA0O9\nSkills you will gain\nSQL\n"
    got = parse_pasted(text)
    assert got["AI For Business"] == {"skills": ["Generative AI"], "tools": ["Blockchain"]}
    assert got["FJXUNADCA0O9"]["skills"] == ["SQL"]


RECOMMENDED = """AI For Business
Skills you'll gain
Category: Generative AI
Generative AI
Category: AI literacy
AI literacy
Machine Learning
Tools you'll learn
Blockchain
Syllabus
Module 1
Skills you'll gain
Vibe coding
Google Workspace
Recommended for you
Google AI Essentials
Skills you'll gain
Presentations
"""


def test_only_first_section_of_each_kind_is_used_recommended_courses_are_ignored():
    got = parse_text(RECOMMENDED)
    assert got["skills"] == ["Generative AI", "AI literacy", "Machine Learning"]
    assert got["tools"] == ["Blockchain"]


def test_category_prefix_is_stripped_and_duplicates_collapse():
    got = parse_text("Skills you'll gain\nCategory: Generative AI\nGenerative AI\nCategory: AI literacy\nai literacy\n")
    assert got["skills"] == ["Generative AI", "AI literacy"]


def test_a_sentence_ends_the_section():
    got = parse_text("Skills you will gain\nSQL\nLearn how to build dashboards and share insights with your whole team today.\nPython\n")
    assert got["skills"] == ["SQL"]


def test_category_label_in_its_own_html_node_is_not_a_skill():
    html = ("<h2>Skills you'll gain</h2><ul><li><span class='sr'>Category:</span> <span>AI literacy</span></li>"
            "<li><span>Category: </span><span>Google Workspace</span></li></ul><h2>Recommended</h2>")
    assert parse_html(html)["skills"] == ["AI literacy", "Google Workspace"]


from pathlib import Path  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "coursera_verify_excerpt.html"


def test_real_coursera_verify_markup_reads_only_the_chips():
    got = parse_html(FIXTURE.read_text("utf-8"))
    assert got["skills"] == ["Graph Theory", "Algorithms", "Probability", "Analysis"]
    assert got["tools"] == []


def test_list_end_closes_the_section_even_without_a_following_heading():
    html = ("<h2>Skills you will gain</h2><ul><li>SQL</li><li>Python</li></ul>"
            "<div><p>Coursera Footer</p></div><span>Extra</span>")
    assert parse_html(html)["skills"] == ["SQL", "Python"]


def test_embedded_json_skills_are_the_fallback_when_the_dom_has_no_section():
    html = ('<div id="root"></div><script>window.__APOLLO_STATE__={"a":{"slug":"x","skills":["Graph Theory","Algorithms",'
            '"Graph Theory"],"ratings":{}}}</script>')
    assert parse_html(html)["skills"] == ["Graph Theory", "Algorithms"]


def test_embedded_json_ignores_non_string_items_and_oversized_arrays():
    assert parse_html('<script>{"skills":[1,{"x":2},"<b>Ok</b>"]}</script>')["skills"] == ["Ok"]
    big = ",".join(f'"S{i}"' for i in range(400))
    assert parse_html('<script>{"skills":[' + big + ']}</script>')["skills"] == []


def test_dom_section_wins_over_embedded_json():
    html = '<h2>Skills you will gain</h2><ul><li>SQL</li></ul><script>{"skills":["Otra"]}</script>'
    assert parse_html(html)["skills"] == ["SQL"]
