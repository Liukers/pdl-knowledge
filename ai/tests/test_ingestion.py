import pytest

from app.ingestion.chunker import (
    CHUNKER_VERSION,
    MAX_CHARS,
    OVERLAP_CHARS,
    chunk_document,
    split_long_block,
)
from app.ingestion.parser import EmptyDocumentError, parse_markdown, parse_text


def test_markdown_heading_tree_and_source_lines():
    parsed = parse_markdown("# 员工手册\n## 休假\n年假十五天。\n# 产品\n## 安装\n使用部署脚本。")
    assert parsed.blocks[0].heading_path == ("员工手册", "休假")
    assert parsed.blocks[0].source_start == 3
    assert parsed.blocks[1].heading_path == ("产品", "安装")
    assert "年假十五天" in parsed.replay_text


def test_text_paragraph_positions_and_special_characters():
    parsed = parse_text("第一段 🚀 & <tag>\n\n第二段　全角空格")
    assert [(block.source_start, block.source_end) for block in parsed.blocks] == [(1, 1), (2, 2)]
    assert parsed.replay_text == "第一段 🚀 & <tag>\n\n第二段　全角空格"


def test_empty_document_never_succeeds():
    for text in ("", "\n\n", "# 只有标题"):
        with pytest.raises(EmptyDocumentError):
            parse_markdown(text) if text.startswith("#") else parse_text(text)


def test_no_paragraph_newline_is_one_stable_block():
    parsed = parse_text("没有分段的一整行")
    assert len(parsed.blocks) == 1
    chunks = chunk_document(parsed)
    assert len(chunks) == 1 and chunks[0].content == "没有分段的一整行"


def test_long_paragraph_hard_split_with_80_character_overlap():
    parsed = parse_text("甲" * 1700)
    segments = split_long_block(parsed.blocks[0])
    assert all(len(segment.text) <= MAX_CHARS for segment in segments)
    assert segments[0].text[-OVERLAP_CHARS:] == segments[1].text[:OVERLAP_CHARS]
    chunks = chunk_document(parsed)
    assert "".join(chunk.content for chunk in chunks).count("甲") >= 1700


def test_small_paragraphs_merge_toward_target_and_order_is_stable():
    parsed = parse_text("\n\n".join(f"第{i}段" + "字" * 180 for i in range(8)))
    first = chunk_document(parsed)
    second = chunk_document(parsed)
    assert first == second
    assert all(len(chunk.content) <= MAX_CHARS for chunk in first)
    assert len(first[0].content) >= 500
    assert [chunk.index for chunk in first] == list(range(len(first)))


def test_chunk_metadata_and_version():
    parsed = parse_markdown("# 标题\n" + "内容" * 400)
    chunk = chunk_document(parsed)[0]
    assert CHUNKER_VERSION == "v1"
    assert chunk.heading_path == ("标题",)
    assert len(chunk.content_hash) == 64
    assert chunk.source_positions == ((2, 2),)
