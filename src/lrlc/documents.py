"""Text out of an uploaded document (PDF or Word .docx), cut into parts that can be classified one by one.

The classifiers read at most 128 tokens and the translator works best on a few sentences, so a document is split
into its paragraphs, and a long paragraph into groups of sentences. Only documents that contain text are supported:
a scanned PDF (pictures of pages) has none, and is refused with a message that says so.
"""
from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

MAX_BYTES = 10_000_000       # upload limit
MAX_PAGES = 60               # PDF pages read
MAX_PARTS = 100              # parts classified (about 2 s each with "classify by meaning")
MAX_PART_CHARS = 450         # a longer paragraph is cut at sentence ends
MIN_PART_CHARS = 15          # page numbers, lone headings… are skipped
MAX_XML_BYTES = 30_000_000   # a .docx whose text part unpacks larger than this is refused (zip bomb)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SENTENCE_END = re.compile(r"(?<=[.!?;።፧؟])\s+")
BULLETS = re.compile("[\ufffd\uf0b7\u2022\u25aa\u25cf\u2023\u2043]")   # bullet signs (and unreadable ones)


class DocumentError(ValueError):
    """The file can't be read: the message is shown to the user."""


def kind_of(filename: str) -> str:
    name = filename.lower()
    for ext in ("pdf", "docx"):
        if name.endswith("." + ext):
            return ext
    raise DocumentError("Only PDF and Word (.docx) documents can be read here; CSV and .txt files are read directly.")


def extract(data: bytes, filename: str) -> dict:
    """{kind, pages, parts: [str], characters, truncated} for a PDF or .docx file."""
    kind = kind_of(filename)
    if not data:
        raise DocumentError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise DocumentError(f"The file is too large (the limit is {MAX_BYTES // 1_000_000} MB).")
    paragraphs, pages = (_pdf if kind == "pdf" else _docx)(data)
    parts = [p for para in paragraphs for p in split_paragraph(para)]
    if not parts:
        raise DocumentError("No text found in this document. If it is a scan (pictures of pages), "
                            "it has no text to read: copy the text in, or use a PDF with selectable text.")
    return {"kind": kind, "pages": pages, "parts": parts[:MAX_PARTS], "characters": sum(map(len, parts)),
            "truncated": len(parts) > MAX_PARTS}


def split_paragraph(text: str) -> list[str]:
    """One paragraph → parts of at most MAX_PART_CHARS, cut between sentences (or words, for one huge sentence)."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < MIN_PART_CHARS or not re.search(r"[^\W\d_]{2}", text):   # too short, or no word in it
        return []
    if len(text) <= MAX_PART_CHARS:
        return [text]
    parts, current = [], ""
    for sentence in SENTENCE_END.split(text):
        while len(sentence) > MAX_PART_CHARS:                    # a sentence longer than a part: cut at a space
            cut = sentence.rfind(" ", 0, MAX_PART_CHARS)
            cut = cut if cut > 0 else MAX_PART_CHARS
            if current:
                parts.append(current)
                current = ""
            parts.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if current and len(current) + 1 + len(sentence) > MAX_PART_CHARS:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return [p for p in parts if len(p) >= MIN_PART_CHARS]


def _pdf(data: bytes) -> tuple[list[str], int]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("This PDF is protected by a password.")
        pages = [_pdf_page(page) for page in reader.pages[:MAX_PAGES]]
        return _drop_repeated(pages), len(reader.pages)
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as e:
        raise DocumentError(f"This PDF could not be read ({e.__class__.__name__}).") from e


def _pdf_page(page) -> list[str]:
    """A page's paragraphs. The text comes as lines with their height on the page: a gap between two lines clearly
    larger than the usual line spacing (or a jump back up, e.g. a new column) starts a new paragraph."""
    lines: list[list] = []                       # [y, text, font of the last piece]
    def visit(text, cm, tm, font, _size):
        if not text.strip():
            return
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        text = BULLETS.sub(" ", text.replace("\n", " "))
        font = (font or {}).get("/BaseFont")
        if lines and abs(lines[-1][0] - y) < 1.5:
            prev = lines[-1][1]
            # bold and plain text are separate pieces: put back the space between them when the font changes
            if font != lines[-1][2] and text[:1].isalpha() and (prev[-1:].isalpha() or prev[-1:] in ".,;:!?)"):
                prev += " "
            lines[-1][1], lines[-1][2] = prev + text, font
        else:
            lines.append([y, text, font])
    plain = page.extract_text(visitor_text=visit) or ""
    if len(lines) < 2:
        return _pdf_paragraphs(plain)
    gaps = sorted(a[0] - b[0] for a, b in zip(lines, lines[1:]) if a[0] > b[0])
    usual = gaps[len(gaps) // 4] if gaps else 0     # the line spacing inside paragraphs
    text = ""
    for i, (y, line, _) in enumerate(lines):
        if i and (lines[i - 1][0] - y > 1.3 * usual or y > lines[i - 1][0]):
            text += "\n\n"
        else:
            text += "\n"
        text += line.strip()
    return _pdf_paragraphs(text)


def _drop_repeated(pages: list[list[str]]) -> list[str]:
    """All pages' paragraphs, without the running headers and footers: short lines found on several pages
    (page numbers aside, e.g. "Report title · Page 3")."""
    def key(p):
        return re.sub(r"\d+", "#", re.sub(r"\s+", " ", p)).strip().lower()
    seen: dict[str, int] = {}
    for page in pages:
        for k in {key(p) for p in page if len(p) < 150}:
            seen[k] = seen.get(k, 0) + 1
    if len(pages) < 3:
        return [p for page in pages for p in page]
    return [p for page in pages for p in page if seen.get(key(p), 0) < max(2, len(pages) // 3)]


def _pdf_paragraphs(page_text: str) -> list[str]:
    """PDF text comes as lines: join them into paragraphs. A blank line, or a short line ending a sentence, ends one."""
    paragraphs, current = [], []
    lines = [l.strip() for l in page_text.splitlines()]
    longest = max((len(l) for l in lines), default=0)
    for line in lines:
        if not line:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        if current and current[-1].endswith("-") and line[:1].islower():   # word cut at the line end
            current[-1] = current[-1][:-1] + line
        else:
            current.append(line)
        if line[-1:] in ".!?።؟" and len(line) < 0.7 * longest:       # last line of a paragraph
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def _docx(data: bytes) -> tuple[list[str], int]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_XML_BYTES:
                raise DocumentError("This Word document is too large to read.")
            xml = z.read(info)
    except KeyError as e:
        raise DocumentError("This is not a Word document (.docx).") from e
    except zipfile.BadZipFile as e:
        raise DocumentError("This is not a Word .docx file. An old .doc file must first be saved as .docx.") from e
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:       # Word never writes these: refuse instead of expanding them
        raise DocumentError("This Word document could not be read.")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as e:
        raise DocumentError("This Word document could not be read.") from e
    paragraphs = []
    for p in root.iter(W + "p"):
        text = "".join(" " if el.tag in (W + "tab", W + "br") else (el.text or "")
                       for el in p.iter() if el.tag in (W + "t", W + "tab", W + "br"))
        if text.strip():
            paragraphs.append(text)
    return paragraphs, 0
