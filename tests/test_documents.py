"""Tests for reading uploaded PDF and Word documents (src/lrlc/documents.py and /api/extract-text)."""
import io
import os
import zipfile

import pytest
from fastapi.testclient import TestClient

from lrlc.documents import MAX_PART_CHARS, DocumentError, extract, split_paragraph

os.environ["WARM_UP"] = "0"
from webapp.server import app  # noqa: E402

PARA_1 = "Kungiyar kwallon kafa ta Kano Pillars ta lashe wasan karshe a gasar Firimiya ta Najeriya."
PARA_2 = "Serikali ya Tanzania imetangaza bajeti mpya ya afya kwa hospitali za mikoa."


def make_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with real (selectable) text: one line of text per entry, "" for a blank line."""
    ops = ["BT", "/F1 11 Tf", "14 TL", "50 780 Td"]
    for line in lines:
        ops.append(f"({line}) Tj T*" if line else "T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


def make_docx(paragraphs: list[str]) -> bytes:
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {ns}><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def test_pdf_paragraphs_become_parts():
    def two_lines(p):  # a paragraph wrapped over two lines
        cut = p.index(" ", len(p) // 2)
        return [p[:cut], p[cut + 1:]]
    lines = [*two_lines(PARA_1), "", *two_lines(PARA_2), "", "3"]
    r = extract(make_pdf(lines), "news.pdf")
    assert r["kind"] == "pdf" and r["pages"] == 1
    assert r["parts"] == [PARA_1, PARA_2]          # the page number "3" is not a part


def test_docx_paragraphs_become_parts():
    r = extract(make_docx([PARA_1, "", PARA_2]), "News.DOCX")
    assert r["kind"] == "docx" and r["parts"] == [PARA_1, PARA_2]


def test_long_paragraph_is_cut_between_sentences():
    text = " ".join([PARA_1, PARA_2] * 6)
    parts = split_paragraph(text)
    assert len(parts) > 1 and all(len(p) <= MAX_PART_CHARS for p in parts)
    assert all(p.endswith(".") for p in parts)
    assert " ".join(parts) == text


def test_unreadable_files_give_a_clear_message():
    with pytest.raises(DocumentError, match="scan"):
        extract(make_pdf(["", "12"]), "scan.pdf")       # no words in it
    with pytest.raises(DocumentError, match="not a Word"):
        extract(b"not a zip", "old.docx")
    with pytest.raises(DocumentError, match="PDF and Word"):
        extract(b"x", "picture.png")


def test_extract_text_endpoint():
    client = TestClient(app)
    r = client.post("/api/extract-text", params={"filename": "news.docx"}, content=make_docx([PARA_1, PARA_2]))
    assert r.status_code == 200 and r.json()["parts"] == [PARA_1, PARA_2]
    bad = client.post("/api/extract-text", params={"filename": "news.pdf"}, content=b"%PDF-broken")
    assert bad.status_code == 400 and bad.json()["detail"]
