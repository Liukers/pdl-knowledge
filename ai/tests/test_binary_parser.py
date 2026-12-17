import io

import pytest
from docx import Document
from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from app.ingestion.binary_parser import parse_bytes, parse_docx_bytes, parse_pdf_bytes
from app.ingestion.parser import EmptyDocumentError


def docx_sample():
    output = io.BytesIO()
    document = Document()
    document.add_heading("产品手册", level=1)
    document.add_heading("部署", level=2)
    document.add_paragraph("使用 Docker Compose 部署。")
    document.add_paragraph("第二段说明。")
    document.save(output)
    return output.getvalue()


def pdf_sample(pages=("第一页文本", "第二页文本")):
    output = io.BytesIO()
    pdf = canvas.Canvas(output)
    for text in pages:
        pdf.drawString(72, 720, text.encode("ascii", "ignore").decode() or f"Page text {len(text)}")
        pdf.showPage()
    pdf.save()
    return output.getvalue()


def test_docx_headings_paragraphs_and_positions():
    parsed = parse_docx_bytes(docx_sample())
    assert parsed.blocks[0].heading_path == ("产品手册", "部署")
    assert parsed.blocks[0].source_start == 3
    assert parsed.blocks[1].source_end == 4
    assert "Docker Compose" in parsed.replay_text


def test_multipage_pdf_sources():
    parsed = parse_pdf_bytes(pdf_sample(("Page one", "Page two", "Page three")))
    assert len(parsed.blocks) == 3
    assert [(block.source_start, block.source_end) for block in parsed.blocks] == [
        (1, 1),
        (2, 2),
        (3, 3),
    ]


def test_empty_scanned_and_damaged_pdf_fail_explicitly():
    output = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(output)
    with pytest.raises(EmptyDocumentError, match="扫描件或无文本"):
        parse_pdf_bytes(output.getvalue())
    with pytest.raises((ValueError, EmptyDocumentError)):
        parse_pdf_bytes(b"%PDF- damaged")


def test_damaged_docx_fails():
    with pytest.raises(ValueError, match="DOCX"):
        parse_docx_bytes(b"PK not a docx")


def test_binary_dispatch_keeps_text_support():
    assert parse_bytes("sample.txt", "文本".encode()).replay_text == "文本"
