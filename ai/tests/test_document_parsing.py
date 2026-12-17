import json
import uuid
from types import SimpleNamespace

from app.lifecycle import document_parsing_response


def parsing_fixture():
    document_id = uuid.uuid4()
    document = SimpleNamespace(
        id=document_id,
        current_version=1,
        filename="员工手册-v1.md",
        failure_reason="扫描件或无文本 PDF 不支持",
    )
    ready = SimpleNamespace(
        version=1,
        filename="员工手册-v1.md",
        status="ready",
        parser="markdown",
        chunker_version="v1",
    )
    failed = SimpleNamespace(
        version=2,
        filename="扫描件.pdf",
        status="failed",
        parser="pdf",
        chunker_version="v1",
    )
    return document, ready, failed


def test_ready_version_ignores_new_version_failure_and_excludes_embedding():
    document, ready, failed = parsing_fixture()
    chunk = SimpleNamespace(
        chunk_index=0,
        heading_path=["员工手册", "休假"],
        token_count=8,
        content="正式员工年假十五天",
        embedding=[0.25] * 1024,
    )
    result = document_parsing_response(document, ready, [failed, ready], None, [chunk], "原文")
    assert result["version"] == 1
    assert result["status"] == "ready"
    assert result["failure_reason"] is None
    assert result["chunks"][0]["character_count"] == len(chunk.content)
    serialized = json.dumps(result, ensure_ascii=False)
    assert "embedding" not in serialized
    assert "0.25" not in serialized


def test_failed_version_has_its_own_reason_and_no_stale_chunks():
    document, ready, failed = parsing_fixture()
    job = SimpleNamespace(last_error="扫描件或无文本 PDF 不支持")
    result = document_parsing_response(document, failed, [failed, ready], job, [], None)
    assert result["version"] == 2
    assert result["status"] == "failed"
    assert result["failure_reason"] == "扫描件或无文本 PDF 不支持"
    assert result["parsed_text"] is None
    assert result["chunks"] == []
    assert [item["version"] for item in result["versions"]] == [2, 1]
