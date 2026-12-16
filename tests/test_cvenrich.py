import pytest

from certfolio.cvenrich import enrich
from certfolio.schema import CATEGORIES


@pytest.mark.parametrize("title,issuer,section,cat,skill", [
    ("SQL (Advanced)", "HackerRank", 1, "Ingeniería de software", "SQL"),
    ("Quantum Mechanics", "University of Colorado Boulder", 2, "Ciencias", "Mecánica cuántica"),
    ("Linear Algebra", "x", 2, "Matemáticas y estadística", "Álgebra lineal"),
    ("Fundamentals of Quantitative Modeling", "Wharton", 3, "Finanzas cuantitativas", "Modelado cuantitativo"),
    ("Game Theory II: Advanced Applications", "Stanford", 3, "Finanzas y economía", "Teoría de juegos"),
    ("Use AI Responsibly", "Google", 4, "Ciencia de datos e IA", "IA responsable"),
    ("Foundations of Cybersecurity", "Google", 4, "Ciberseguridad", "Ciberseguridad"),
    ("Accelerate Your Job Search with AI", "Google", 4, "Negocios", "Búsqueda de empleo"),
    ("Français Débutant A1", "Università di Napoli", 5, "Idiomas", "Francés"),
    ("Introduction to Psychology", "Yale University", 5, "Humanidades y derecho", "Psicología"),
    ("Agile Project Management", "Google", 5, "Negocios", "Agile"),
])
def test_enrich_known(title, issuer, section, cat, skill):
    c, s = enrich(title, issuer, section)
    assert c == cat and skill in s


def test_enrich_caps_skills_and_uses_closed_categories():
    c, s = enrich("Number Theory and Cryptography Combinatorics graph theory algebra", "UCSD", 2)
    assert c in CATEGORIES and len(s) <= 4
