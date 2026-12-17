"""
Tests for app.services.document_parser.extract_text

These tests verify:
  - Real newline characters are used (not literal backslash-n strings).
  - Multiple PDF pages are separated by a blank line.
  - DOCX paragraphs and table rows are interleaved in document order.
  - Unsupported file types raise UnsupportedDocumentError.
  - Blank pages/paragraphs are skipped without raising.

PyMuPDF and python-docx are real dependencies; we build minimal in-memory
fixtures rather than mocking the libraries so the integration path is covered.
"""
import io
import pytest

from app.services.document_parser import extract_text, UnsupportedDocumentError


# ── helpers ──────────────────────────────────────────────────────────────────

def make_pdf_bytes(pages: list[str]) -> bytes:
    """Create a minimal multi-page PDF using PyMuPDF."""
    import fitz

    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=595, height=842)  # A4
        page.insert_text((50, 100), text, fontsize=11)
    return doc.tobytes()


def make_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    """
    Create a minimal DOCX in memory.

    If table_rows is supplied the table is inserted *between* the first and
    second paragraph so we can verify document-order interleaving.
    """
    from docx import Document

    doc = Document()

    # First paragraph before the optional table
    if paragraphs:
        doc.add_paragraph(paragraphs[0])

    if table_rows:
        tbl = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row_data in enumerate(table_rows):
            for c_idx, cell_text in enumerate(row_data):
                tbl.cell(r_idx, c_idx).text = cell_text

    # Remaining paragraphs after the table
    for para in paragraphs[1:]:
        doc.add_paragraph(para)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ── PDF tests ─────────────────────────────────────────────────────────────────

def test_pdf_single_page_returns_text():
    content = make_pdf_bytes(["Criterion 1 Curricular Aspects"])
    result = extract_text("ssr.pdf", content)
    assert "Criterion 1" in result
    assert "Curricular Aspects" in result


def test_pdf_multiple_pages_use_real_newline_not_literal():
    content = make_pdf_bytes(["Page one content", "Page two content"])
    result = extract_text("ssr.pdf", content)

    # Must NOT contain the literal two-character sequence backslash + n
    assert r"\n" not in result, "Literal \\n found — newline joining is broken"


def test_pdf_multiple_pages_separated_by_blank_line():
    content = make_pdf_bytes(["First page text", "Second page text"])
    result = extract_text("ssr.pdf", content)

    # Pages should be separated by exactly one blank line (\n\n)
    assert "\n\n" in result
    assert "First page text" in result
    assert "Second page text" in result


def test_pdf_blank_pages_are_skipped():
    content = make_pdf_bytes(["Real content", "", "More content"])
    result = extract_text("ssr.pdf", content)
    # Should not raise, and blank page should not produce extra blank lines
    assert "Real content" in result
    assert "More content" in result
    # No triple newline from blank page gap
    assert "\n\n\n" not in result


# ── DOCX tests ────────────────────────────────────────────────────────────────

def test_docx_paragraphs_use_real_newline():
    content = make_docx_bytes(["Paragraph one", "Paragraph two"])
    result = extract_text("ssr.docx", content)

    assert r"\n" not in result, "Literal \\n found — newline joining is broken"
    assert "Paragraph one" in result
    assert "Paragraph two" in result


def test_docx_table_rows_included():
    content = make_docx_bytes(
        ["Intro paragraph"],
        table_rows=[["Header A", "Header B"], ["Value 1", "Value 2"]],
    )
    result = extract_text("ssr.docx", content)
    assert "Header A" in result
    assert "Value 1" in result
    # Table cells are pipe-separated
    assert "|" in result


def test_docx_table_interleaved_in_document_order():
    """
    The table is inserted between paragraph[0] and paragraph[1].
    Extracted text must have paragraph[0] BEFORE table content BEFORE paragraph[1].
    """
    content = make_docx_bytes(
        ["BEFORE_TABLE", "AFTER_TABLE"],
        table_rows=[["TABLE_ROW_CELL"]],
    )
    result = extract_text("ssr.docx", content)

    before_pos = result.index("BEFORE_TABLE")
    table_pos = result.index("TABLE_ROW_CELL")
    after_pos = result.index("AFTER_TABLE")

    assert before_pos < table_pos < after_pos, (
        f"Document order not preserved: BEFORE at {before_pos}, "
        f"TABLE at {table_pos}, AFTER at {after_pos}"
    )


def test_docx_blank_paragraphs_skipped():
    content = make_docx_bytes(["Line one", "", "Line two"])
    result = extract_text("ssr.docx", content)
    # Blank entry produces no output but function must not raise
    assert "Line one" in result
    assert "Line two" in result


# ── Unsupported format ────────────────────────────────────────────────────────

def test_unsupported_extension_raises():
    with pytest.raises(UnsupportedDocumentError):
        extract_text("report.txt", b"some text")


def test_unsupported_extension_message():
    with pytest.raises(UnsupportedDocumentError, match="PDF and DOCX"):
        extract_text("report.xlsx", b"data")
