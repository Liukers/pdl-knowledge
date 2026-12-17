import hashlib
from dataclasses import dataclass

from app.ingestion.parser import ParsedDocument, SourceBlock

CHUNKER_VERSION = "v1"
MIN_CHARS = 500
MAX_CHARS = 800
OVERLAP_CHARS = 80


@dataclass(frozen=True)
class Chunk:
    index: int
    heading_path: tuple[str, ...]
    content: str
    content_hash: str
    token_count: int
    source_positions: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Segment:
    text: str
    block: SourceBlock


def split_long_block(block: SourceBlock) -> list[Segment]:
    if len(block.text) <= MAX_CHARS:
        return [Segment(block.text, block)]
    segments = []
    step = MAX_CHARS - OVERLAP_CHARS
    for start in range(0, len(block.text), step):
        content = block.text[start : start + MAX_CHARS].strip()
        if content:
            segments.append(Segment(content, block))
        if start + MAX_CHARS >= len(block.text):
            break
    return segments


def chunk_document(document: ParsedDocument) -> list[Chunk]:
    segments = [segment for block in document.blocks for segment in split_long_block(block)]
    merged: list[list[Segment]] = []
    current: list[Segment] = []
    current_length = 0
    for segment in segments:
        added = len(segment.text) + (1 if current else 0)
        if current and current_length + added > MAX_CHARS:
            merged.append(current)
            current = []
            current_length = 0
            added = len(segment.text)
        current.append(segment)
        current_length += added
    if current:
        merged.append(current)
    chunks = []
    for group in merged:
        content = "\n".join(segment.text for segment in group).strip()
        if not content:
            continue
        block = group[0].block
        positions = tuple(
            (segment.block.source_start, segment.block.source_end) for segment in group
        )
        chunks.append(
            Chunk(
                index=len(chunks),
                heading_path=block.heading_path,
                content=content,
                content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                token_count=max(1, len(content) // 2),
                source_positions=positions,
            )
        )
    if not chunks:
        raise ValueError("不能生成空索引")
    return chunks
