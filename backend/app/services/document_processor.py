"""Extracts text from PDF and DOCX files. Never adds text that is not in the document."""
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.schemas.workflow import TextBlock

MAX_PAGES = 300
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MARGIN = 0.1  # share of the page height searched for running headers and footers

MIME_TYPES = {
    "pdf": {"application/pdf"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
}
MAGIC_BYTES = {"pdf": b"%PDF-", "docx": b"PK\x03\x04"}


class DocumentError(ValueError):
    """The document cannot be processed. The message is safe to show to the user."""


@dataclass
class ExtractedDocument:
    blocks: list[TextBlock]
    page_count: int | None


def extract_document(data: bytes, file_type: str) -> ExtractedDocument:
    if not data:
        raise DocumentError("The file is empty.")
    if not data.startswith(MAGIC_BYTES[file_type]):
        raise DocumentError(f"The file content is not a valid {file_type.upper()} document.")
    document = _extract_pdf(data) if file_type == "pdf" else _extract_docx(data)
    if not any(re.search(r"\w", block.text) for block in document.blocks):
        hint = " It may be a scanned document, which needs OCR first." if file_type == "pdf" else ""
        raise DocumentError(f"No readable text was found in the document.{hint}")
    return document


def _clean(text: str) -> str:
    # PostgreSQL rejects NUL, and DOCX export rejects other control characters.
    return " ".join(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text).split())


def _extract_pdf(data: bytes) -> ExtractedDocument:
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentError("The PDF is damaged or cannot be opened.") from exc
    with pdf:
        if pdf.needs_pass:
            raise DocumentError("The PDF is password protected.")
        if len(pdf) > MAX_PAGES:
            raise DocumentError(f"The PDF has more than {MAX_PAGES} pages.")
        raw = []  # (page, in_margin, text)
        try:
            for index, page in enumerate(pdf, start=1):
                height = page.rect.height
                for block in page.get_text("blocks", sort=True):
                    if block[6] == 0 and (text := _clean(block[4])):
                        in_margin = block[3] < height * MARGIN or block[1] > height * (1 - MARGIN)
                        raw.append((index, in_margin, text))
        except Exception as exc:
            raise DocumentError("The PDF text could not be read.") from exc
        page_count = len(pdf)

    # Running headers and footers repeat on several pages, give or take a page number.
    def key(text: str) -> str:
        return re.sub(r"\d+", "#", text)

    repeats = Counter(key(text) for _, in_margin, text in raw if in_margin)
    blocks: list[TextBlock] = []
    for page_number, in_margin, text in raw:
        if in_margin and (repeats[key(text)] > 1 or re.fullmatch(r"(page )?\d+( of \d+)?", text, re.I)):
            continue
        previous = blocks[-1] if blocks else None
        if previous and not re.search(r"[.:;!?]$", previous.text) and re.match(r"[a-z]", text):
            previous.text += f" {text}"  # a paragraph split by a line or page break
        else:
            blocks.append(TextBlock(text=text, page=page_number, paragraph=len(blocks) + 1))
    return ExtractedDocument(blocks, page_count)


def _extract_docx(data: bytes) -> ExtractedDocument:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise DocumentError("The DOCX is too large once decompressed.")
        document = Document(io.BytesIO(data))
        blocks: list[TextBlock] = []

        def add(text: str, is_heading: bool = False) -> None:
            if cleaned := _clean(text):
                blocks.append(
                    TextBlock(text=cleaned, paragraph=len(blocks) + 1, is_heading=is_heading)
                )

        for item in document.iter_inner_content():
            if isinstance(item, Paragraph):
                style = (item.style.name or "") if item.style else ""
                add(item.text, style.startswith("Heading"))
            elif isinstance(item, Table):
                for row in item.rows:
                    # Merged cells repeat, so keep each distinct cell once.
                    cells = dict.fromkeys(_clean(cell.text) for cell in row.cells)
                    add(" | ".join(c for c in cells if c))
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("The DOCX is damaged or cannot be opened.") from exc
    return ExtractedDocument(blocks, None)
