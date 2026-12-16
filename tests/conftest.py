import io

import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def make_pdf(text="Certificate of Completion. Machine Learning Specialization. DeepLearning.AI. Issued 2025-03-02. "
                  "This is a sufficiently long line of certificate text.", link=None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(72, 700, text[:90])
    if len(text) > 90:
        c.drawString(72, 680, text[90:180])
    if link:
        c.linkURL(link, (72, 600, 300, 620), relative=0)
    c.showPage()
    c.save()
    return buf.getvalue()


def make_blank_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.showPage()
    c.save()
    return buf.getvalue()


def make_png(size=(800, 600), color=(30, 90, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def pdf_bytes():
    return make_pdf()


@pytest.fixture
def png_bytes():
    return make_png()


GOOD_JSON = (
    '{"title": "Machine Learning Specialization", "issuer": "DeepLearning.AI", "issue_date": "2025-03-02",'
    ' "expiry_date": null, "category": "Ciencia de datos e IA", "skills": ["Python", "Regression"],'
    ' "credential_id": null, "verification_url": null, "language": "en", "summary": "Curso.",'
    ' "confidence": {"title": 0.95, "issuer": 0.95, "issue_date": 0.9}}'
)


class FakeProvider:
    def __init__(self, reply=GOOD_JSON, error=None):
        self.reply = reply
        self.error = error
        self.calls = []

    def complete(self, system, user, image=None):
        self.calls.append({"system": system, "user": user, "image": image})
        if self.error:
            raise self.error
        return self.reply
