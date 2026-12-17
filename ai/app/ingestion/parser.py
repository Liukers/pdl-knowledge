from dataclasses import dataclass


class EmptyDocumentError(ValueError):
    pass


@dataclass(frozen=True)
class SourceBlock:
    text: str
    heading_path: tuple[str, ...]
    source_start: int
    source_end: int


@dataclass(frozen=True)
class ParsedDocument:
    blocks: tuple[SourceBlock, ...]
    replay_text: str


def parse_markdown(text: str) -> ParsedDocument:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    headings: dict[int, str] = {}
    blocks: list[SourceBlock] = []
    paragraph: list[str] = []
    start_line = 0

    def flush(end_line: int) -> None:
        nonlocal paragraph, start_line
        content = "\n".join(paragraph).strip()
        if content:
            path = tuple(headings[level] for level in sorted(headings))
            blocks.append(SourceBlock(content, path, start_line, end_line))
        paragraph = []

    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#") and len(stripped) > 1:
            level = len(stripped) - len(stripped.lstrip("#"))
            if level <= 6 and len(stripped) > level and stripped[level] == " ":
                flush(number - 1)
                headings[level] = stripped[level + 1 :].strip()
                for old_level in list(headings):
                    if old_level > level:
                        del headings[old_level]
                continue
        if not stripped:
            flush(number - 1)
            continue
        if not paragraph:
            start_line = number
        paragraph.append(line)
    flush(len(lines))
    return build_result(blocks, text)


def parse_text(text: str) -> ParsedDocument:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    parts = normalized.split("\n\n")
    blocks = []
    for index, part in enumerate(parts, start=1):
        content = part.strip()
        if content:
            blocks.append(SourceBlock(content, (), index, index))
    return build_result(blocks, normalized)


def build_result(blocks: list[SourceBlock], replay_text: str) -> ParsedDocument:
    if not blocks or not any(block.text.strip() for block in blocks):
        raise EmptyDocumentError("文档没有可索引文本")
    return ParsedDocument(tuple(blocks), replay_text.strip())


def parse_document(filename: str, text: str) -> ParsedDocument:
    if filename.lower().endswith(".md"):
        return parse_markdown(text)
    return parse_text(text)
