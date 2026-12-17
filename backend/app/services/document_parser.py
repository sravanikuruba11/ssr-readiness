from pathlib import Path
from io import BytesIO

import fitz  # PyMuPDF
from docx import Document
from docx.oxml.ns import qn


class UnsupportedDocumentError(ValueError):
    pass


def _iter_block_items(doc: Document):
    """
    Yield paragraphs and tables from a DOCX document in document order.

    python-docx exposes ``doc.paragraphs`` and ``doc.tables`` as separate
    flat lists, which breaks positional interleaving when tables appear
    between paragraphs.  Walking the XML body element directly preserves
    the original document order.
    """
    body = doc.element.body
    for child in body:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "p":
            # Wrap in a Paragraph proxy so callers get .text as usual
            from docx.text.paragraph import Paragraph
            yield "paragraph", Paragraph(child, doc)
        elif tag == "tbl":
            from docx.table import Table
            yield "table", Table(child, doc)


def extract_text(filename: str, content: bytes) -> str:
    """
    Extract plain text from a PDF or DOCX file, preserving paragraph and
    section structure so that downstream heading-detection works correctly.

    PDF  — pages are concatenated with a single blank line between them.
           PyMuPDF's get_text("text") already terminates each page with a
           newline, so joining pages with "\n" would produce double spacing.
           We strip each page's trailing whitespace then join with "\n\n".

    DOCX — paragraphs and table rows are yielded in document order (not
           in two separate passes), so headings that appear above or inside
           tables keep their correct relative position.
    """
    suffix = Path(filename).suffix.lower()

    if suffix == ".pdf":
        with fitz.open(stream=content, filetype="pdf") as pdf:
            pages = [page.get_text("text").rstrip() for page in pdf]
        # Drop blank pages, then separate pages with a blank line so section
        # headings at the top of a new page are not concatenated with the
        # last line of the previous page.
        return "\n\n".join(p for p in pages if p)

    if suffix == ".docx":
        doc = Document(BytesIO(content))
        chunks: list[str] = []
        for kind, item in _iter_block_items(doc):
            if kind == "paragraph":
                text = item.text.strip()
                if text:
                    chunks.append(text)
            else:  # table
                for row in item.rows:
                    cell_texts = [cell.text.strip() for cell in row.cells]
                    row_text = " | ".join(t for t in cell_texts if t)
                    if row_text:
                        chunks.append(row_text)
        return "\n".join(chunks)

    raise UnsupportedDocumentError("Only PDF and DOCX files are supported.")
