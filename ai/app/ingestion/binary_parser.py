import io

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.ingestion.parser import EmptyDocumentError, SourceBlock, build_result, parse_document


def parse_docx_bytes(content: bytes):
    try:
        document = DocxDocument(io.BytesIO(content))
    except Exception as error:
        raise ValueError("损坏或不受支持的 DOCX") from error
    headings: dict[int, str] = {}
    blocks = []
    replay = []
    for index, paragraph in enumerate(document.paragraphs, start=1):
        text = paragraph.text.strip()
        if not text:
            continue
        replay.append(text)
        style = paragraph.style.name if paragraph.style else ""
        if style.startswith("Heading "):
            try:
                level = int(style.split()[-1])
            except ValueError:
                level = 1
            headings[level] = text
            for old in list(headings):
                if old > level:
                    del headings[old]
            continue
        path = tuple(headings[level] for level in sorted(headings))
        blocks.append(SourceBlock(text, path, index, index))
    return build_result(blocks, "\n".join(replay))


def parse_pdf_bytes(content: bytes):
    try:
        reader = PdfReader(io.BytesIO(content))
        blocks = []
        replay = []
        for number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                replay.append(text)
                blocks.append(SourceBlock(text, (), number, number))
    except Exception as error:
        raise ValueError("损坏或不受支持的 PDF") from error
    if not blocks:
        raise EmptyDocumentError("扫描件或无文本 PDF 不支持")
    return build_result(blocks, "\n\n".join(replay))


def parse_bytes(filename: str, content: bytes):
    lower = filename.lower()
    if lower.endswith(".docx"):
        return parse_docx_bytes(content)
    if lower.endswith(".pdf"):
        return parse_pdf_bytes(content)
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("文本文件必须为 UTF-8") from error
    return parse_document(filename, text)
