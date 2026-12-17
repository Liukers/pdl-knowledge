import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from app.evaluation_markdown import build_evaluation_markdown


def report_fixture(legacy=False):
    run_id = uuid.uuid4()
    dataset = SimpleNamespace(
        version="v1 | 冻结",
        content_sha256="a" * 64,
        cases=[
            {
                "id": "case_1",
                "question": "年假 | 如何计算？<script>alert(1)</script>",
                "answerable": True,
                "heading_path": ["员工手册", "休假"],
            },
            {
                "id": "case_2",
                "question": "未知问题",
                "answerable": False,
            },
        ],
    )
    document = SimpleNamespace(filename="员工手册.md")
    snapshot = {
        "chat_model": "chat-model",
        "chat_vendor": "custom_vendor",
        "chat_thinking_mode": "disabled",
        "chunker_version": "v1",
        "candidate_count": 20,
        "top_k": 8,
        "embedding_space": {
            "model": "embedding-model",
            "provider": "custom",
            "dimensions": 1024,
            "generation": 2,
            "similarity_threshold": 0.5,
        },
    }
    if not legacy:
        snapshot["document_version"] = 3
        snapshot["prompt_version"] = "prompt-v1"
    run = SimpleNamespace(
        id=run_id,
        status="done" if not legacy else "failed",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        completed_at=None if legacy else datetime(2026, 1, 1, 0, 2, tzinfo=UTC),
        config_snapshot=snapshot,
        metrics={}
        if legacy
        else {
            "recall_at_5": 0.85,
            "rejection_rate": 0.9,
            "citation_mapping_rate": 1,
            "avg_first_token_latency_ms": 100,
            "avg_latency_ms": 1200,
        },
        request_id=str(uuid.uuid4()),
        created_by=42,
    )
    results = [
        SimpleNamespace(
            case_id="case_1",
            status="done",
            hit=True,
            outcome="answered",
            citation_correct=True,
            first_token_latency_ms=100,
            latency_ms=1200,
            error=None,
            top_chunk_ids=[str(uuid.uuid4())],
        ),
        SimpleNamespace(
            case_id="case_2",
            status="failed" if legacy else "done",
            hit=None,
            outcome="no_evidence",
            citation_correct=None,
            first_token_latency_ms=None,
            latency_ms=50,
            error="<img src=x onerror=alert(1)> | 无候选" if legacy else None,
            top_chunk_ids=[],
        ),
    ]
    return run, dataset, document, results


def test_markdown_is_self_contained_escaped_and_excludes_internal_ids():
    run, dataset, document, results = report_fixture()
    report = build_evaluation_markdown(run, dataset, document, results)
    for expected in (
        "Recall@5 | 85.00%",
        "无依据拒答率 | 90.00%",
        "引用映射正确率 | 100.00%",
        "文档版本 | 3",
        "提示词版本 | prompt-v1",
        "平均首 Token 延迟 | 100 ms",
        "员工手册.md（员工手册 / 休假）",
        "无失败用例。",
    ):
        assert expected in report
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in report
    assert "<script>" not in report
    assert "年假 \\| 如何计算？" in report
    assert "case\\_1" in report
    for forbidden in (
        str(run.id),
        run.request_id,
        results[0].top_chunk_ids[0],
        "created_by",
        "request_id",
        "chunk_id",
        "conversation_id",
    ):
        assert forbidden not in report


def test_legacy_report_marks_unknown_and_contains_failure_detail():
    run, dataset, document, results = report_fixture(legacy=True)
    report = build_evaluation_markdown(run, dataset, document, results)
    assert "文档版本 | 未记录" in report
    assert "提示词版本 | 未记录" in report
    assert "完成时间 | 未记录" in report
    assert "Recall@5 | 未记录" in report
    assert "失败用例下钻" in report
    assert "&lt;img src=x onerror=alert(1)&gt; \\| 无候选" in report
    assert "<img" not in report
