import uuid

from app.citations import CitationStreamFilter, validate_citations


class Chunk:
    def __init__(self, value):
        self.id = uuid.uuid4()
        self.content = f"content-{value}"


class Candidate:
    def __init__(self, value):
        self.chunk = Chunk(value)


def test_valid_invalid_duplicate_and_missing_citations():
    candidates = [Candidate(1), Candidate(2)]
    corrected, valid, invalid = validate_citations("答案[1][2][99][1]", candidates)
    assert [item["ordinal"] for item in valid] == [1, 2]
    assert invalid == [99] and "[99]" not in corrected and "[1]" in corrected
    assert len({item["chunk_id"] for item in valid}) == 2


def test_no_reference_produces_no_fake_citation():
    corrected, valid, invalid = validate_citations("没有编号的回答", [Candidate(1)])
    assert corrected == "没有编号的回答" and valid == [] and invalid == []


def test_stream_filter_removes_split_invalid_citations_without_buffering_valid_text():
    stream_filter = CitationStreamFilter(2)
    output = [stream_filter.push(token) for token in ["答案[1]", "，攻击[9", "9]结束", "[", "2]"]]
    output.append(stream_filter.flush())
    assert output == ["答案[1]", "，攻击", "结束", "", "[2]", ""]
    assert "[99]" not in "".join(output)
    assert "[1]" in "".join(output) and "[2]" in "".join(output)


def test_stream_filter_flushes_incomplete_literal_bracket():
    stream_filter = CitationStreamFilter(1)
    assert stream_filter.push("普通文本[") == "普通文本"
    assert stream_filter.flush() == "["
