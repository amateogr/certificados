"""Build a clearly fictional demo site (never touches ./data).

Usage: python scripts/make_demo.py [OUT_DIR]   (default: dist-demo)
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from certfolio.store import Store  # noqa: E402

DEMO = [
    ("Fundamentos de análisis de datos", "Instituto Ejemplo", "2025-03-02", None, "Ciencia de datos e IA", ["Python", "Estadística", "Visualización"], "DEMO-0001", "es"),
    ("Redes y seguridad básica", "Academia Demo", "2025-08", "2026-08", "Ciberseguridad", ["TCP/IP", "Firewalls", "Criptografía", "Linux"], "DEMO-0002", "es"),
    ("Cálculo multivariable", "Universidad Ficticia", "2024-12-10", None, "Matemáticas y estadística", ["Cálculo", "Álgebra lineal"], None, "es"),
    ("Machine Learning aplicado", "Instituto Ejemplo", "2024-06", None, "Ciencia de datos e IA", ["Python", "Regresión", "Clasificación", "scikit-learn", "Validación cruzada"], "DEMO-0004", "en"),
    ("Derivados y gestión de riesgo", "Escuela Cuantitativa Demo", "2023-11-20", "2025-11-20", "Finanzas cuantitativas", ["Opciones", "Black-Scholes", "VaR"], "DEMO-0005", "en"),
    ("Edición de video profesional", "Academia Demo", "2023", None, "Diseño y multimedia", ["Montaje", "Color", "Audio"], None, "es"),
    ("Inglés avanzado C1", "Centro de Idiomas Ejemplo", "2022-05-15", None, "Idiomas", ["Inglés"], "DEMO-0007", "en"),
    ("Estructuras de datos en C", "Universidad Ficticia", None, None, "Ingeniería de software", ["C", "Punteros", "Algoritmos", "Memoria"], None, "es"),
]


def fake_cert_png(title: str, issuer: str, tint: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (800, 600), (250, 248, 243))
    d = ImageDraw.Draw(img)
    d.rectangle((24, 24, 776, 576), outline=tint, width=6)
    d.rectangle((48, 48, 752, 552), outline=tint, width=1)
    d.text((60, 90), "CERTIFICADO DE EJEMPLO", fill=tint)
    d.text((60, 260), title[:48], fill=(30, 28, 22))
    d.text((60, 300), issuer, fill=(90, 86, 72))
    d.text((60, 500), "DATOS FICTICIOS - SOLO DEMOSTRACION", fill=(160, 60, 40))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def main(out: str = "dist-demo") -> None:
    tints = [(15, 92, 90), (143, 77, 16), (70, 60, 140), (150, 40, 60)]
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(tmp)
        for n, (title, issuer, issued, expiry, cat, skills, cred, lang) in enumerate(DEMO):
            cid = f"{n + 1:02d}" + "de" * 5
            rec = {
                "id": cid, "title": title, "issuer": issuer, "issue_date": issued, "expiry_date": expiry,
                "category": cat, "skills": skills, "credential_id": cred, "verification_url": None,
                "language": lang, "summary": f"Certificado ficticio de «{title}» emitido por {issuer}.",
                "confidence": {}, "status": "ok", "issues": [],
                "source": {"type": "file", "name": "demo.png", "url": None, "sha256": cid * 6},
                "thumbnail": None, "original": None, "added_at": "2026-12-14",
            }
            thumb = fake_cert_png(title, issuer, tints[n % len(tints)]) if n != 5 else None
            store.save(rec, thumb, None, None)
        subprocess.run(
            [sys.executable, "-m", "certfolio", "build", "--out", out, "--data-root", tmp, "--demo"],
            cwd=ROOT, check=True,
        )


if __name__ == "__main__":
    main(*sys.argv[1:2])
