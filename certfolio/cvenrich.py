"""Categoría y habilidades para filas del CV, derivadas SOLO del título/institución.

No hay red ni documento fuente para estas filas, así que las habilidades son una
etiqueta honesta de lo que el título dice (confianza 0.5 en el registro).
"""
from __future__ import annotations

import re

_CATEGORY_RULES: list[tuple[str, str]] = [
    (r"quantum|thermodynamics|big bang|biology|little stuff|big stuff|specialty topics", "Ciencias"),
    (r"quantitative modeling", "Finanzas cuantitativas"),
    (r"toefl|english for science|chinese|français|busuu|diploma de inglés|learn english now", "Idiomas"),
    (r"law|psychology|creativity|talmud|critical thinking", "Humanidades y derecho"),
    (r"job search", "Negocios"),
    (r"cyber|ethical hacking|kali|security risks", "Ciberseguridad"),
    (r"big data|data science|\bai\b|artificial intelligence|generative|prompt|claude|fluency", "Ciencia de datos e IA"),
]
_SECTION_DEFAULT = {1: "Ingeniería de software", 2: "Matemáticas y estadística",
                    3: "Finanzas y economía", 4: "Ciberseguridad", 5: "Negocios"}

_SKILL_RULES: list[tuple[str, list[str]]] = [
    (r"software engineer\b", ["Ingeniería de software", "Resolución de problemas"]),
    (r"problem solving \(", ["Resolución de problemas", "Algoritmos"]),
    (r"\bsql\b", ["SQL", "Bases de datos"]),
    (r"javascript", ["JavaScript"]), (r"\bjava\b(?!script)", ["Java"]),
    (r"\bpython\b", ["Python"]), (r"c#", ["C#"]), (r"^go \(", ["Go"]),
    (r"^node \(", ["Node.js"]), (r"\bcss\b", ["CSS"]), (r"\bhtml\b", ["HTML"]),
    (r"c for everyone", ["C", "Programación estructurada"]),
    (r"dynamic programming", ["Programación dinámica"]),
    (r"np-complete", ["NP-completitud"]),
    (r"algorithm|divide and conquer|greedy|shortest paths|graph search", ["Algoritmos", "Estructuras de datos"]),
    (r"big data", ["Big Data"]), (r"data science", ["Ciencia de datos"]),
    (r"software engineering|software design|programming foundations|java programming", ["Ingeniería de software"]),
    (r"recommendation system", ["Sistemas de recomendación"]),
    (r"web design|user experience", ["Diseño web", "UX"]),
    (r"combinatorics", ["Combinatoria", "Probabilidad"]),
    (r"graph theory", ["Teoría de grafos"]),
    (r"number theory", ["Teoría de números", "Criptografía"]),
    (r"delivery problem", ["Optimización", "Algoritmos"]),
    (r"discrete mathematics|mathematical thinking", ["Matemática discreta", "Razonamiento matemático"]),
    (r"linear algebra", ["Álgebra lineal"]), (r"algebra", ["Álgebra"]),
    (r"calculus|limits", ["Cálculo"]), (r"quantum", ["Mecánica cuántica"]),
    (r"thermodynamics", ["Termodinámica"]), (r"big bang", ["Cosmología"]),
    (r"genetics", ["Genética", "Biología celular"]), (r"evolution", ["Evolución", "Ecología"]),
    (r"biology", ["Biología"]),
    (r"blockchain", ["Blockchain", "Criptomonedas"]),
    (r"raising capital", ["Financiamiento"]), (r"investment technology", ["Inversión", "IA"]),
    (r"financial technology|payment|software ate finance", ["FinTech"]),
    (r"quantitative modeling", ["Modelado cuantitativo"]),
    (r"financial markets", ["Mercados financieros"]),
    (r"foundations of finance|corporate finance", ["Finanzas corporativas"]),
    (r"behavioral finance", ["Finanzas conductuales"]),
    (r"microeconomics", ["Microeconomía"]), (r"narrative economics", ["Economía narrativa"]),
    (r"mechanism design", ["Diseño de mecanismos", "Teoría de juegos"]),
    (r"game theory", ["Teoría de juegos"]),
    (r"prompt", ["Ingeniería de prompts", "IA generativa"]),
    (r"responsibly", ["IA responsable"]), (r"productivity", ["Productividad con IA"]),
    (r"fluency", ["Fluidez en IA"]), (r"claude", ["Claude", "IA generativa"]),
    (r"generative", ["IA generativa"]),
    (r"\bai\b|artificial intelligence", ["Inteligencia artificial"]),
    (r"ethical hacking|kali", ["Hacking ético"]), (r"kali", ["Kali Linux"]),
    (r"security risks", ["Gestión de riesgos de seguridad"]),
    (r"network", ["Redes", "Seguridad de redes"]), (r"linux", ["Linux"]),
    (r"vulnerabilities", ["Gestión de vulnerabilidades"]),
    (r"detection and response", ["Detección y respuesta"]),
    (r"cybersecurity jobs|job search", ["Búsqueda de empleo"]),
    (r"cyber|security", ["Ciberseguridad"]),
    (r"international business", ["Negocios internacionales"]),
    (r"marketing", ["Marketing"]), (r"supply chain", ["Cadena de suministro", "Logística"]),
    (r"finance and accounting", ["Finanzas internacionales", "Contabilidad"]),
    (r"entry strategies", ["Estrategia de entrada a mercados"]),
    (r"agile", ["Agile"]), (r"project", ["Gestión de proyectos"]),
    (r"competitive advantage|business strategy|corporate strategy", ["Estrategia empresarial"]),
    (r"customer value", ["Valor para el cliente"]),
    (r"inclusive", ["Liderazgo inclusivo"]),
    (r"teaming|teams|psychological safety", ["Trabajo en equipo"]),
    (r"leader", ["Liderazgo"]),
    (r"critical thinking", ["Pensamiento crítico"]),
    (r"problem-solving and predictions", ["Resolución de problemas", "Predicción"]),
    (r"designing the organization|managing the organization", ["Diseño organizacional"]),
    (r"operations management", ["Gestión de operaciones"]),
    (r"human capital", ["Capital humano"]), (r"negotiat", ["Negociación"]),
    (r"business law", ["Derecho empresarial"]), (r"common law", ["Derecho común inglés"]),
    (r"psychology", ["Psicología"]), (r"creativity", ["Creatividad"]),
    (r"talmud", ["Estudios talmúdicos"]),
    (r"toefl", ["TOEFL", "Inglés académico"]),
    (r"english for science", ["Inglés técnico"]),
    (r"chinese", ["Chino mandarín"]), (r"français", ["Francés"]),
    (r"mckinsey", ["Desarrollo profesional"]),
    (r"business strategy|strategic leadership|international business", ["Estrategia empresarial"]),
    (r"learn english now", ["Inglés académico", "Pensamiento crítico"]),
]
MAX_SKILLS = 4


def enrich(title: str, issuer: str, section: int) -> tuple[str, list[str]]:
    hay = f"{title} {issuer}".lower()
    category = next((c for pat, c in _CATEGORY_RULES if re.search(pat, hay)), None)
    if category is None:
        category = _SECTION_DEFAULT.get(section, "Otro")
    skills: list[str] = []
    for pat, names in _SKILL_RULES:
        if re.search(pat, hay):
            for n in names:
                if n not in skills:
                    skills.append(n)
    return category, skills[:MAX_SKILLS]
